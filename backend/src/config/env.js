import dotenv from 'dotenv';
import path from 'path';
import { fileURLToPath } from 'url';
import { z } from 'zod';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

// Load .env from backend root or workspace root
dotenv.config({ path: path.resolve(__dirname, '../../.env') });
dotenv.config();

const envSchema = z.object({
  PORT: z.coerce.number().default(5000),
  NODE_ENV: z.enum(['development', 'production', 'test']).default('development'),
  CLIENT_URL: z.string().url().default('http://localhost:5173'),
  AI_SERVICE_URL: z.string().url().default('http://localhost:8000'),
  JWT_SECRET: z.string().min(32, 'JWT_SECRET must be at least 32 characters long').default(
    process.env.NODE_ENV === 'test'
      ? 'test_jwt_secret_must_be_at_least_32_characters_long_for_security'
      : 'development_fallback_secret_must_be_32_chars_long_for_dev'
  ),
  JWT_EXPIRES_IN: z.string().default('7d'),
  MAX_FILE_SIZE: z.coerce.number().default(5242880), // 5 MB
  MONGODB_URI: z.string().refine(
    (uri) => uri.startsWith('mongodb+srv://') || uri.startsWith('mongodb://'),
    { message: 'MONGODB_URI must be a valid MongoDB connection string (Atlas mongodb+srv:// recommended)' }
  ).default('mongodb+srv://user:pass@cluster.mongodb.net/autoflow_ai')
});

const parsedEnv = envSchema.safeParse(process.env);

if (!parsedEnv.success) {
  console.error('Invalid environment variables detected:', JSON.stringify(parsedEnv.error.format(), null, 2));
  throw new Error('Environment configuration validation failed.');
}

export const env = {
  ...parsedEnv.data,
  UPLOAD_DIR: path.resolve(__dirname, '../../uploads/temp')
};
