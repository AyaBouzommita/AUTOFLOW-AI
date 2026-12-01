import { describe, it, expect } from 'vitest';
import supertest from 'supertest';
import app from '../src/app.js';
import jwt from 'jsonwebtoken';
import { env } from '../src/config/env.js';
import { verifyOwnership } from '../src/middleware/authMiddleware.js';

const request = supertest(app);

describe('E. API and Centralized Error Handling', () => {
  it('GET /api/health should return 200 with service status', async () => {
    const res = await request.get('/api/health');
    expect(res.status).toBe(200);
    expect(res.body).toHaveProperty('status', 'ok');
    expect(res.body).toHaveProperty('service', 'autoflow-backend');
    expect(res.body).toHaveProperty('timestamp');
  });

  it('GET /api/unknown-route should return standardized 404', async () => {
    const res = await request.get('/api/non-existent-endpoint');
    expect(res.status).toBe(404);
    expect(res.body).toEqual({
      success: false,
      error: 'Endpoint not found: GET /api/non-existent-endpoint'
    });
  });

  it('POST /api/auth/register should return 400 when body fails Zod validation', async () => {
    const res = await request.post('/api/auth/register').send({
      name: 'A', // too short (< 2)
      email: 'not-an-email',
      password: 'weak' // < 8 and missing uppercase/digit
    });

    expect(res.status).toBe(400);
    expect(res.body.success).toBe(false);
    expect(res.body.error).toBe('Validation failed');
    expect(Array.isArray(res.body.details)).toBe(true);
    expect(res.body.details.length).toBeGreaterThanOrEqual(3);
  });

  it('POST /api/auth/login should return 400 when email is invalid', async () => {
    const res = await request.post('/api/auth/login').send({
      email: 'bad-email-format',
      password: 'somepassword'
    });

    expect(res.status).toBe(400);
    expect(res.body.success).toBe(false);
    expect(res.body.error).toBe('Validation failed');
  });

  it('Protected routes should return 401 when Authorization header is missing', async () => {
    const res = await request.get('/api/workflows');
    expect(res.status).toBe(401);
    expect(res.body.success).toBe(false);
    expect(res.body.error).toMatch(/Missing or malformed authorization token/i);
  });

  it('Protected routes should return 401 when token is invalid or corrupted', async () => {
    const res = await request.get('/api/workflows').set('Authorization', 'Bearer invalid.jwt.token');
    expect(res.status).toBe(401);
    expect(res.body.success).toBe(false);
    expect(res.body.error).toMatch(/Invalid authorization token/i);
  });

  it('Protected routes should return 401 when token is expired', async () => {
    // Generate token with negative expiresIn (-1s)
    const expiredToken = jwt.sign({ userId: '507f1f77bcf86cd799439011' }, env.JWT_SECRET, {
      algorithm: 'HS256',
      expiresIn: -1
    });

    const res = await request.get('/api/workflows').set('Authorization', `Bearer ${expiredToken}`);
    expect(res.status).toBe(401);
    expect(res.body.success).toBe(false);
    expect(res.body.error).toMatch(/expired/i);
  });

  it('verifyOwnership helper should correctly distinguish user ownership', () => {
    const userA = { _id: '650000000000000000000001' };
    const userB = { _id: '650000000000000000000002' };

    const resourceA = { userId: userA._id };
    const resourceWithPopulatedUser = { userId: { _id: userA._id } };

    expect(verifyOwnership(resourceA, userA)).toBe(true);
    expect(verifyOwnership(resourceWithPopulatedUser, userA)).toBe(true);
    expect(verifyOwnership(resourceA, userB)).toBe(false);
    expect(verifyOwnership(null, userA)).toBe(false);
  });
});
