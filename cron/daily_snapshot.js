/* eslint-disable no-console */
// Daily snapshot script.
// Intended to be run via OS cron/scheduler, not automatically by the app.
// It reads current official prices for each product and appends a PriceHistory entry
// and updates rolling features (avg7, avg30, avg90, vol30).

require('dotenv').config();
const mongoose = require('mongoose');
const connectDB = require('../backend/config/database');
const Product = require('../backend/models/Product');
const PriceHistory = require('../backend/models/PriceHistory');

async function computeRollingFeaturesForProduct(productId, asOfDate) {
  const endDate = asOfDate;
  const startDate = new Date(endDate.getTime() - 365 * 24 * 60 * 60 * 1000);

  const history = await PriceHistory.find({
    productId,
    date: { $gte: startDate, $lte: endDate },
  })
    .sort({ date: 1 })
    .lean();

  if (!history.length) return {};

  const rollingAvg = (windowDays) => {
    const cutoff = new Date(
      endDate.getTime() - windowDays * 24 * 60 * 60 * 1000
    );
    const window = history.filter((h) => h.date >= cutoff);
    if (!window.length) return null;
    return (
      window.reduce((sum, h) => sum + h.listing_price, 0) / window.length
    );
  };

  const avg7 = rollingAvg(7);
  const avg30 = rollingAvg(30);
  const avg90 = rollingAvg(90);

  const vol30 = (() => {
    const cutoff = new Date(
      endDate.getTime() - 30 * 24 * 60 * 60 * 1000
    );
    const window = history.filter((h) => h.date >= cutoff);
    if (window.length < 2) return null;
    const mean =
      window.reduce((sum, h) => sum + h.listing_price, 0) / window.length;
    const variance =
      window.reduce(
        (sum, h) => sum + Math.pow(h.listing_price - mean, 2),
        0
      ) / (window.length - 1);
    return Math.sqrt(variance);
  })();

  return { avg7, avg30, avg90, vol30 };
}

async function run() {
  await connectDB();
  const today = new Date();

  const products = await Product.find({ isActive: true, stock: { $gt: 0 } });
  console.log(`Found ${products.length} active products for daily snapshot`);

  for (const product of products) {
    const historyDoc = new PriceHistory({
      productId: product._id,
      sku: product.sku || undefined,
      date: today,
      listing_price: product.price,
      storage: product.storage,
      // condition could be extended on product schema later
    });

    await historyDoc.save();

    const rolling = await computeRollingFeaturesForProduct(product._id, today);

    if (Object.keys(rolling).length) {
      await PriceHistory.updateOne(
        { _id: historyDoc._id },
        {
          $set: rolling,
        }
      );
    }
  }

  await mongoose.connection.close();
  console.log('Daily snapshot completed');
}

run().catch((err) => {
  console.error(err);
  mongoose.connection.close();
  process.exit(1);
});


