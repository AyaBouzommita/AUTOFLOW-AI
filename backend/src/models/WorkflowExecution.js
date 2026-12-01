import mongoose from 'mongoose';

const taskResultSchema = new mongoose.Schema(
  {
    taskId: {
      type: String,
      required: true,
      trim: true
    },
    taskName: {
      type: String,
      required: true,
      trim: true
    },
    toolUsed: {
      type: String,
      required: true,
      enum: ['csv_inspection', 'csv_analysis', 'calculator', 'report_generation']
    },
    status: {
      type: String,
      required: true,
      enum: ['success', 'failed', 'skipped']
    },
    outputData: {
      type: mongoose.Schema.Types.Mixed,
      default: null
    },
    durationMs: {
      type: Number,
      default: 0
    },
    executedAt: {
      type: Date,
      default: Date.now
    }
  },
  { _id: false }
);

const validationCheckSchema = new mongoose.Schema(
  {
    checkName: { type: String, required: true },
    passed: { type: Boolean, required: true },
    details: { type: String, default: '' }
  },
  { _id: false }
);

const validationResultsSchema = new mongoose.Schema(
  {
    isValid: { type: Boolean, required: true, default: false },
    checksPerformed: { type: [validationCheckSchema], default: [] },
    missingFields: { type: [String], default: [] },
    discrepancies: { type: [String], default: [] }
  },
  { _id: false }
);

const finalReportSchema = new mongoose.Schema(
  {
    summary: { type: String, required: true },
    markdownContent: { type: String, required: true },
    tables: { type: [mongoose.Schema.Types.Mixed], default: [] },
    recommendations: { type: [String], default: [] },
    generatedAt: { type: Date, default: Date.now }
  },
  { _id: false }
);

const errorDetailsSchema = new mongoose.Schema(
  {
    code: { type: String, default: 'INTERNAL_ERROR' },
    message: { type: String, required: true },
    stack: { type: String, default: null }
  },
  { _id: false }
);

export const EXECUTION_STATUSES = ['Pending', 'Running', 'Completed', 'Failed', 'Cancelled'];

const workflowExecutionSchema = new mongoose.Schema(
  {
    workflowId: {
      type: mongoose.Schema.Types.ObjectId,
      ref: 'Workflow',
      required: true,
      index: true
    },
    userId: {
      type: mongoose.Schema.Types.ObjectId,
      ref: 'User',
      required: true,
      index: true
    },
    planVersion: {
      type: Number,
      required: true
    },
    planHash: {
      type: String,
      required: true,
      trim: true
    },
    plannerOutput: {
      type: mongoose.Schema.Types.Mixed,
      required: true
    },
    approvedPlan: {
      type: mongoose.Schema.Types.Mixed,
      required: true
    },
    executionStatus: {
      type: String,
      required: true,
      enum: EXECUTION_STATUSES,
      default: 'Pending'
    },
    currentTask: {
      type: String,
      default: null
    },
    taskResults: {
      type: [taskResultSchema],
      default: []
    },
    validationResults: {
      type: validationResultsSchema,
      default: null
    },
    finalReport: {
      type: finalReportSchema,
      default: null
    },
    errorDetails: {
      type: errorDetailsSchema,
      default: null
    },
    startedAt: {
      type: Date,
      default: null
    },
    completedAt: {
      type: Date,
      default: null
    },
    durationMs: {
      type: Number,
      default: 0
    }
  },
  {
    timestamps: true
  }
);

// Performance compound indexes for historical querying
workflowExecutionSchema.index({ workflowId: 1, createdAt: -1 });
workflowExecutionSchema.index({ userId: 1, createdAt: -1 });
workflowExecutionSchema.index({ executionStatus: 1 });

export const WorkflowExecution = mongoose.model('WorkflowExecution', workflowExecutionSchema);
export default WorkflowExecution;
