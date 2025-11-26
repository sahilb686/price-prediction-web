/* eslint-disable no-console */
// Node script to import historical prices from a CSV file into PriceHistory collection.
// Usage:
//   MONGODB_URI="mongodb://localhost:27017/cashify" node scripts/import_price_history.js path/to/iphone_synthetic_prices.csv

const fs = require('fs');
const path = require('path');
const csv = require('csv-parser');
const mongoose = require('mongoose');
require('dotenv').config();

const connectDB = require('../backend/config/database');
const PriceHistory = require('../backend/models/PriceHistory');
const Product = require('../backend/models/Product');

async function main() {
  const csvPath = process.argv[2];
  if (!csvPath) {
    console.error('Please provide path to CSV file as first argument');
    process.exit(1);
  }

  await connectDB();

  const fullPath = path.resolve(csvPath);
  console.log(`Importing price history from ${fullPath}`);

  const productCache = new Map();

  function resolveProductIdBySkuOrName(row) {
    // This mapping can be customized. For now, we assume CSV has "productId" or "sku" or "name".
    return (async () => {
      if (row.productId) {
        return row.productId;
      }
      const lookupKey = row.sku || row.name;
      if (!lookupKey) return null;
      if (productCache.has(lookupKey)) return productCache.get(lookupKey);

      const query = row.sku
        ? { sku: row.sku }
        : { name: new RegExp(`^${lookupKey}$`, 'i') };

      const product = await Product.findOne(query).select('_id').lean();
      if (!product) return null;
      productCache.set(lookupKey, product._id.toString());
      return product._id.toString();
    })();
  }

  const docs = [];

  fs.createReadStream(fullPath)
    .pipe(csv())
    .on('data', (row) => {
      docs.push(row);
    })
    .on('end', async () => {
      console.log(`Read ${docs.length} rows, resolving products and inserting...`);
      const bulk = [];

      for (const row of docs) {
        try {
          const productId = await resolveProductIdBySkuOrName(row);
          if (!productId) {
            console.warn('Skipping row with unknown product', row);
            continue;
          }

          const date = new Date(row.date || row.Date);
          if (Number.isNaN(date.getTime())) {
            console.warn('Skipping row with invalid date', row.date);
            continue;
          }

          bulk.push({
            insertOne: {
              document: {
                productId,
                sku: row.sku || null,
                date,
                listing_price: Number(row.listing_price || row.price),
                storage: row.storage ? Number(row.storage) : undefined,
                condition: row.condition || undefined,
                avg7: row.avg7 ? Number(row.avg7) : undefined,
                avg30: row.avg30 ? Number(row.avg30) : undefined,
                avg90: row.avg90 ? Number(row.avg90) : undefined,
                vol30: row.vol30 ? Number(row.vol30) : undefined,
                day_of_week: row.day_of_week ? Number(row.day_of_week) : undefined,
                month: row.month ? Number(row.month) : undefined,
                days_since_release: row.ageDays
                  ? Number(row.ageDays)
                  : row.days_since_release
                  ? Number(row.days_since_release)
                  : undefined,
                sold_count: row.sold_count ? Number(row.sold_count) : undefined,
              },
            },
          });
        } catch (err) {
          console.error('Error processing row', err);
        }
      }

      if (bulk.length) {
        await PriceHistory.bulkWrite(bulk);
        console.log(`Inserted ${bulk.length} price history documents`);
      } else {
        console.log('No valid rows to insert');
      }

      await mongoose.connection.close();
      process.exit(0);
    });
}

main().catch((err) => {
  console.error(err);
  mongoose.connection.close();
  process.exit(1);
});


