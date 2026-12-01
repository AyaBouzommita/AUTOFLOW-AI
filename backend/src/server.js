import app from './app.js';
import { env } from './config/env.js';
import { connectDB, disconnectDB } from './config/db.js';

const startServer = async () => {
  try {
    // Connect to MongoDB Atlas
    console.log('[Server] Connecting to MongoDB Atlas...');
    await connectDB();

    const server = app.listen(env.PORT, () => {
      console.log(`[AutoFlow AI Backend] Server running in ${env.NODE_ENV} mode on port ${env.PORT}`);
      console.log(`[AutoFlow AI Backend] Allowed Client Origin: ${env.CLIENT_URL}`);
      console.log(`[AutoFlow AI Backend] AI Service URL: ${env.AI_SERVICE_URL}`);
    });

    // Graceful Shutdown Handlers
    const shutdown = async (signal) => {
      console.log(`\n[Server] Received ${signal}. Starting graceful shutdown...`);
      server.close(async () => {
        console.log('[Server] HTTP server closed.');
        await disconnectDB();
        process.exit(0);
      });
    };

    process.on('SIGINT', () => shutdown('SIGINT'));
    process.on('SIGTERM', () => shutdown('SIGTERM'));
  } catch (error) {
    console.error(`[Server] Fatal startup error: ${error.message}`);
    process.exit(1);
  }
};

startServer();
