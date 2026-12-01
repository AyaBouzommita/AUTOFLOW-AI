import { describe, it, expect, vi, beforeEach } from 'vitest';
import supertest from 'supertest';
import app from '../src/app.js';
import jwt from 'jsonwebtoken';
import { env } from '../src/config/env.js';
import { User } from '../src/models/User.js';
import { Workflow } from '../src/models/Workflow.js';

const request = supertest(app);

describe('A. Authentication and Data Isolation', () => {
  const userAId = '650000000000000000000001';
  const userBId = '650000000000000000000002';
  const workflowId = '650000000000000000000010';

  const tokenUserA = jwt.sign({ userId: userAId }, env.JWT_SECRET, {
    algorithm: 'HS256',
    expiresIn: '1h'
  });

  const tokenUserB = jwt.sign({ userId: userBId }, env.JWT_SECRET, {
    algorithm: 'HS256',
    expiresIn: '1h'
  });

  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(User, 'findById').mockReturnValue({
      select: vi.fn().mockImplementation(() =>
        Promise.resolve({
          _id: userBId,
          name: 'User B',
          email: 'userb@example.com'
        })
      )
    });
  });

  it('POST /api/auth/register should return 409 if email already exists', async () => {
    vi.spyOn(User, 'findOne').mockResolvedValue({ _id: userAId, email: 'existing@example.com' });

    const res = await request.post('/api/auth/register').send({
      name: 'Existing User',
      email: 'existing@example.com',
      password: 'Password123'
    });

    expect(res.status).toBe(409);
    expect(res.body.success).toBe(false);
    expect(res.body.error).toMatch(/already exists/i);
  });

  it('POST /api/auth/login should return 401 if password does not match', async () => {
    const mockUser = {
      _id: userAId,
      email: 'user@example.com',
      passwordHash: 'hashed_password',
      comparePassword: vi.fn().mockResolvedValue(false)
    };

    vi.spyOn(User, 'findOne').mockReturnValue({
      select: vi.fn().mockResolvedValue(mockUser)
    });

    const res = await request.post('/api/auth/login').send({
      email: 'user@example.com',
      password: 'WrongPassword123'
    });

    expect(res.status).toBe(401);
    expect(res.body.success).toBe(false);
    expect(res.body.error).toMatch(/Invalid email or password/i);
  });

  it('User B must NOT be able to view User A workflow (403 Forbidden)', async () => {
    // Workflow belongs to User A
    const mockWorkflow = {
      _id: workflowId,
      userId: userAId,
      name: 'User A Secret Workflow',
      originalPrompt: 'Confidential company data'
    };

    vi.spyOn(Workflow, 'findById').mockResolvedValue(mockWorkflow);

    // User B requests User A's workflow
    const res = await request
      .get(`/api/workflows/${workflowId}`)
      .set('Authorization', `Bearer ${tokenUserB}`);

    expect(res.status).toBe(403);
    expect(res.body.success).toBe(false);
    expect(res.body.error).toMatch(/Access denied/i);
  });

  it('User B must NOT be able to update User A workflow (403 Forbidden)', async () => {
    const mockWorkflow = {
      _id: workflowId,
      userId: userAId,
      name: 'User A Secret Workflow'
    };

    vi.spyOn(Workflow, 'findById').mockResolvedValue(mockWorkflow);

    const res = await request
      .put(`/api/workflows/${workflowId}`)
      .set('Authorization', `Bearer ${tokenUserB}`)
      .send({ name: 'Tampered Name' });

    expect(res.status).toBe(403);
    expect(res.body.success).toBe(false);
  });

  it('User B must NOT be able to delete User A workflow (403 Forbidden)', async () => {
    const mockWorkflow = {
      _id: workflowId,
      userId: userAId,
      name: 'User A Secret Workflow'
    };

    vi.spyOn(Workflow, 'findById').mockResolvedValue(mockWorkflow);

    const res = await request
      .delete(`/api/workflows/${workflowId}`)
      .set('Authorization', `Bearer ${tokenUserB}`);

    expect(res.status).toBe(403);
    expect(res.body.success).toBe(false);
  });
});
