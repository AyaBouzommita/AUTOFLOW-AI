import { describe, it, expect, vi, beforeEach } from 'vitest';
import supertest from 'supertest';
import app from '../src/app.js';
import jwt from 'jsonwebtoken';
import { env } from '../src/config/env.js';
import { Workflow } from '../src/models/Workflow.js';
import { User } from '../src/models/User.js';
import { aiService } from '../src/services/aiService.js';

const request = supertest(app);

describe('B & C. Workflow Lifecycle, Approval Barrier, and Concurrency', () => {
  const testUserId = '650000000000000000000001';
  const otherUserId = '650000000000000000000002';
  const workflowId = '650000000000000000000099';

  const validToken = jwt.sign({ userId: testUserId }, env.JWT_SECRET, {
    algorithm: 'HS256',
    expiresIn: '1h'
  });

  const otherUserToken = jwt.sign({ userId: otherUserId }, env.JWT_SECRET, {
    algorithm: 'HS256',
    expiresIn: '1h'
  });

  // Mock sample tasks and compute genuine SHA-256 hash
  const sampleTasks = [
    {
      id: 'task_1',
      name: 'Inspect Dataset',
      description: 'Check schema and counts',
      tool: 'csv_inspection',
      dependencies: [],
      expected_output: 'Schema summary'
    },
    {
      id: 'task_2',
      name: 'Analyze Trends',
      description: 'Calculate monthly stats',
      tool: 'csv_analysis',
      dependencies: ['task_1'],
      expected_output: 'Monthly statistics'
    }
  ];

  const planHash = Workflow.computePlanHash(sampleTasks);

  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(User, 'findById').mockImplementation((id) => ({
      select: vi.fn().mockResolvedValue({
        _id: String(id),
        name: 'Test User',
        email: 'user@example.com'
      })
    }));
  });

  it('Workflow.computePlanHash should produce a deterministic 64-character SHA-256 hash', () => {
    const hash1 = Workflow.computePlanHash(sampleTasks);
    const hash2 = Workflow.computePlanHash(sampleTasks);

    expect(hash1).toBe(hash2);
    expect(hash1).toHaveLength(64);
    expect(hash1).toMatch(/^[a-f0-9]{64}$/);
  });

  it('POST /api/workflows/:id/approve should reject approval if planHash does not match currentPlan', async () => {
    const mockWorkflow = {
      _id: workflowId,
      userId: testUserId,
      status: 'Awaiting Approval',
      currentPlan: {
        version: 1,
        hash: planHash,
        tasks: sampleTasks
      },
      approvedPlan: null,
      save: vi.fn().mockResolvedValue(true)
    };

    vi.spyOn(Workflow, 'findById').mockResolvedValue(mockWorkflow);

    const res = await request
      .post(`/api/workflows/${workflowId}/approve`)
      .set('Authorization', `Bearer ${validToken}`)
      .send({
        planVersion: 1,
        planHash: 'f'.repeat(64) // Incorrect hash
      });

    expect(res.status).toBe(400);
    expect(res.body.success).toBe(false);
    expect(res.body.error).toMatch(/mismatch/i);
  });

  it('POST /api/workflows/:id/approve should successfully approve when version and hash match', async () => {
    const mockWorkflow = {
      _id: workflowId,
      userId: testUserId,
      status: 'Awaiting Approval',
      currentPlan: {
        version: 1,
        hash: planHash,
        tasks: sampleTasks
      },
      approvedPlan: null,
      save: vi.fn().mockResolvedValue(true)
    };

    vi.spyOn(Workflow, 'findById').mockResolvedValue(mockWorkflow);

    const res = await request
      .post(`/api/workflows/${workflowId}/approve`)
      .set('Authorization', `Bearer ${validToken}`)
      .send({
        planVersion: 1,
        planHash: planHash
      });

    expect(res.status).toBe(200);
    expect(res.body.success).toBe(true);
    expect(mockWorkflow.status).toBe('Approved');
    expect(mockWorkflow.approvedPlan.hash).toBe(planHash);
    expect(mockWorkflow.approvedPlan.version).toBe(1);
  });

  it('POST /api/workflows/:id/execute should return 400 if workflow is not in Approved status', async () => {
    // Simulate findOneAndUpdate returning null because status !== 'Approved'
    vi.spyOn(Workflow, 'findOneAndUpdate').mockResolvedValue(null);
    vi.spyOn(Workflow, 'findById').mockResolvedValue({
      _id: workflowId,
      userId: testUserId,
      status: 'Awaiting Approval' // Not approved yet!
    });

    const res = await request
      .post(`/api/workflows/${workflowId}/execute`)
      .set('Authorization', `Bearer ${validToken}`);

    expect(res.status).toBe(400);
    expect(res.body.success).toBe(false);
    expect(res.body.error).toMatch(/Explicit human approval is required/i);
  });

  it('POST /api/workflows/:id/execute should prevent duplicate concurrent execution (409 Conflict)', async () => {
    // When an execution is already running, findOneAndUpdate with status: 'Approved' returns null
    vi.spyOn(Workflow, 'findOneAndUpdate').mockResolvedValue(null);
    vi.spyOn(Workflow, 'findById').mockResolvedValue({
      _id: workflowId,
      userId: testUserId,
      status: 'Running' // Already running!
    });

    const res = await request
      .post(`/api/workflows/${workflowId}/execute`)
      .set('Authorization', `Bearer ${validToken}`);

    expect(res.status).toBe(409);
    expect(res.body.success).toBe(false);
    expect(res.body.error).toMatch(/already in progress/i);
  });

  it('POST /api/workflows/:id/execute should reject if caller does not own the workflow (403 Forbidden)', async () => {
    vi.spyOn(Workflow, 'findOneAndUpdate').mockResolvedValue(null);
    vi.spyOn(Workflow, 'findById').mockResolvedValue({
      _id: workflowId,
      userId: testUserId, // Belongs to user A
      status: 'Approved'
    });

    // Caller is user B
    const res = await request
      .post(`/api/workflows/${workflowId}/execute`)
      .set('Authorization', `Bearer ${otherUserToken}`);

    expect(res.status).toBe(403);
    expect(res.body.success).toBe(false);
  });

  it('Workflow.prototype.invalidateApproval should reset approvedPlan when plan is modified', () => {
    const workflow = new Workflow({
      userId: testUserId,
      name: 'Test Workflow',
      originalPrompt: 'Analyze data',
      status: 'Approved',
      approvedPlan: { version: 1, hash: planHash, approvedBy: testUserId }
    });

    expect(workflow.status).toBe('Approved');
    expect(workflow.approvedPlan).not.toBeNull();

    // Trigger invalidation
    workflow.invalidateApproval('Prompt modified');

    expect(workflow.status).toBe('Awaiting Approval');
    expect(workflow.approvedPlan).toBeNull();
  });
});
