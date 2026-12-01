import { z } from 'zod';

export const createWorkflowSchema = z.object({
  name: z
    .string({ required_error: 'Workflow name is required' })
    .trim()
    .min(1, 'Workflow name cannot be empty')
    .max(150, 'Workflow name cannot exceed 150 characters'),
  description: z
    .string()
    .trim()
    .max(1000, 'Description cannot exceed 1000 characters')
    .optional()
    .default(''),
  originalPrompt: z
    .string({ required_error: 'Original prompt is required' })
    .trim()
    .min(5, 'Prompt must be at least 5 characters long')
    .max(4000, 'Prompt cannot exceed 4000 characters')
});

export const updateWorkflowSchema = z.object({
  name: z
    .string()
    .trim()
    .min(1, 'Workflow name cannot be empty')
    .max(150, 'Workflow name cannot exceed 150 characters')
    .optional(),
  description: z
    .string()
    .trim()
    .max(1000, 'Description cannot exceed 1000 characters')
    .optional(),
  originalPrompt: z
    .string()
    .trim()
    .min(5, 'Prompt must be at least 5 characters long')
    .max(4000, 'Prompt cannot exceed 4000 characters')
    .optional()
});

export const approvePlanSchema = z.object({
  planVersion: z
    .coerce
    .number({ required_error: 'Plan version is required' })
    .int('Plan version must be an integer')
    .positive('Plan version must be greater than zero'),
  planHash: z
    .string({ required_error: 'Plan hash is required' })
    .trim()
    .length(64, 'Plan hash must be a valid 64-character SHA-256 string')
    .regex(/^[a-f0-9]{64}$/i, 'Plan hash must be a valid hexadecimal string')
});

export { validateRequest } from './authValidator.js';
