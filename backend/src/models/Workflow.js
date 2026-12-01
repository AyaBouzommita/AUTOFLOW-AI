import mongoose from 'mongoose';
import crypto from 'crypto';

const taskSchema = new mongoose.Schema(
  {
    id: {
      type: String,
      required: true,
      trim: true
    },
    name: {
      type: String,
      required: true,
      trim: true
    },
    description: {
      type: String,
      required: true,
      trim: true
    },
    tool: {
      type: String,
      required: true,
      enum: ['csv_inspection', 'csv_analysis', 'calculator', 'report_generation']
    },
    dependencies: {
      type: [String],
      default: []
    },
    expected_output: {
      type: String,
      required: true
    }
  },
  { _id: false }
);

const planSchema = new mongoose.Schema(
  {
    version: {
      type: Number,
      required: true,
      default: 1
    },
    hash: {
      type: String,
      required: true,
      trim: true
    },
    workflow_name: {
      type: String,
      trim: true
    },
    objective: {
      type: String,
      trim: true
    },
    tasks: {
      type: [taskSchema],
      validate: {
        validator: (tasks) => Array.isArray(tasks) && tasks.length > 0,
        message: 'A plan must contain at least one task'
      }
    },
    generatedAt: {
      type: Date,
      default: Date.now
    }
  },
  { _id: false }
);

const approvedPlanSchema = new mongoose.Schema(
  {
    version: {
      type: Number,
      required: true
    },
    hash: {
      type: String,
      required: true,
      trim: true
    },
    approvedAt: {
      type: Date,
      default: Date.now
    },
    approvedBy: {
      type: mongoose.Schema.Types.ObjectId,
      ref: 'User',
      required: true
    }
  },
  { _id: false }
);

const uploadedFileSchema = new mongoose.Schema(
  {
    originalName: { type: String, required: true },
    filename: { type: String, required: true },
    path: { type: String, required: true },
    size: {
      type: Number,
      required: true,
      max: [5242880, 'File size cannot exceed 5 MB']
    },
    mimeType: {
      type: String,
      required: true,
      enum: ['text/csv', 'text/plain', 'application/vnd.ms-excel']
    },
    rowCount: { type: Number, default: 0 },
    columnCount: { type: Number, default: 0 },
    columns: { type: [String], default: [] }
  },
  { _id: false }
);

export const WORKFLOW_STATUSES = [
  'Pending',           // Created, awaiting plan generation
  'Planning',          // Planner Agent generating structured plan
  'Awaiting Approval', // Structured plan generated, awaiting human review
  'Approved',          // Plan explicitly approved for execution
  'Running',           // Execution and Validation Agent active
  'Completed',         // Execution finished and report generated
  'Failed',            // Error during planning or execution
  'Cancelled'          // Cancelled by user
];

const workflowSchema = new mongoose.Schema(
  {
    userId: {
      type: mongoose.Schema.Types.ObjectId,
      ref: 'User',
      required: true,
      index: true
    },
    name: {
      type: String,
      required: [true, 'Workflow name is required'],
      trim: true,
      minlength: [1, 'Workflow name cannot be empty'],
      maxlength: [150, 'Workflow name cannot exceed 150 characters']
    },
    description: {
      type: String,
      default: '',
      trim: true,
      maxlength: [1000, 'Description cannot exceed 1000 characters']
    },
    originalPrompt: {
      type: String,
      required: [true, 'Original prompt is required'],
      trim: true,
      minlength: [5, 'Prompt must be at least 5 characters long'],
      maxlength: [4000, 'Prompt cannot exceed 4000 characters']
    },
    uploadedFile: {
      type: uploadedFileSchema,
      default: null
    },
    status: {
      type: String,
      required: true,
      enum: WORKFLOW_STATUSES,
      default: 'Pending',
      index: true
    },
    currentPlan: {
      type: planSchema,
      default: null
    },
    approvedPlan: {
      type: approvedPlanSchema,
      default: null
    },
    latestExecutionId: {
      type: mongoose.Schema.Types.ObjectId,
      ref: 'WorkflowExecution',
      default: null
    },
    executionStartedAt: {
      type: Date,
      default: null
    }
  },
  {
    timestamps: true
  }
);

// Compound indexes for user query performance
workflowSchema.index({ userId: 1, createdAt: -1 });
workflowSchema.index({ userId: 1, status: 1 });

// Helper to compute deterministic SHA-256 hash of a task list
workflowSchema.statics.computePlanHash = function (tasks) {
  if (!Array.isArray(tasks) || tasks.length === 0) {
    throw new Error('Tasks array must be non-empty to compute plan hash');
  }

  // Canonicalize structure: extract key fields in deterministic order
  const canonicalTasks = tasks.map((t) => ({
    id: String(t.id).trim(),
    name: String(t.name).trim(),
    tool: String(t.tool).trim(),
    dependencies: Array.isArray(t.dependencies) ? [...t.dependencies].sort() : [],
    expected_output: String(t.expected_output).trim()
  }));

  const jsonString = JSON.stringify(canonicalTasks);
  return crypto.createHash('sha256').update(jsonString, 'utf8').digest('hex');
};

// Invalidate approval whenever prompt or file changes
workflowSchema.methods.invalidateApproval = function (reason = 'Plan invalidated') {
  this.approvedPlan = null;
  if (['Approved', 'Running'].includes(this.status)) {
    this.status = 'Awaiting Approval';
  }
};

export const Workflow = mongoose.model('Workflow', workflowSchema);
export default Workflow;
