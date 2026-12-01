import mongoose from 'mongoose';
import { env } from './env.js';

let isConnected = false;

export const connectDB = async (customUri = null) => {
  const uri = customUri || env.MONGODB_URI;

  if (isConnected && mongoose.connection.readyState === 1) {
    return mongoose.connection;
  }

  try {
    const conn = await mongoose.connect(uri, {
      serverSelectionTimeoutMS: 5000,
      autoIndex: true
    });

    isConnected = true;
    console.log(`[MongoDB Atlas] Connected successfully to host: ${conn.connection.host}`);
    return conn.connection;
  } catch (error) {
    console.error(`[MongoDB Atlas] Connection failed: ${error.message}`);
    throw error;
  }
};

export const disconnectDB = async () => {
  if (mongoose.connection.readyState !== 0) {
    await mongoose.disconnect();
    isConnected = false;
    console.log('[MongoDB Atlas] Disconnected successfully');
  }
};

mongoose.connection.on('disconnected', () => {
  isConnected = false;
});

mongoose.connection.on('error', (err) => {
  console.error(`[MongoDB Atlas] Runtime connection error: ${err.message}`);
});
