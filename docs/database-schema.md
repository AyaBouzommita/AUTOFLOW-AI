# Database Schema Specification

AutoFlow AI uses MongoDB with Mongoose ODM.

## Collections

### 1. `users`
Stores user identity, hashed credentials, and timestamps.

- `_id`: ObjectId
- `name`: String (Required, trimmed)
- `email`: String (Required, unique, lowercase, indexed)
- `passwordHash`: String (Required, excluded by default)
- `avatar`: String (Optional URL)
- `createdAt`: Date
- `updatedAt`: Date

### 2. `workflows`
Tracks workflow definitions and associated file metadata.

- `_id`: ObjectId
- `userId`: ObjectId (Ref: User, indexed)
- `name`: String (Required)
- `description`: String
- `originalPrompt`: String (Required)
- `uploadedFile`: Object
  - `originalName`: String
  - `filename`: String (UUID sanitized)
  - `path`: String
  - `size`: Number (Bytes)
  - `mimeType`: String
  - `rowCount`: Number
  - `columnCount`: Number
  - `columns`: Array of Strings
- `status`: String (`Pending`, `Planning`, `Awaiting Approval`, `Running`, `Completed`, `Failed`, `Cancelled`)
- `latestExecutionId`: ObjectId (Ref: WorkflowExecution)
- `createdAt`: Date (Indexed)
- `updatedAt`: Date

### 3. `workflow_executions`
Maintains execution traces, task breakdowns, verification logs, and reports.

- `_id`: ObjectId
- `workflowId`: ObjectId (Ref: Workflow, indexed)
- `userId`: ObjectId (Ref: User, indexed)
- `plannerOutput`: Object (Structured plan from Agent 1)
- `approvedPlan`: Object (Plan approved by user)
- `executionStatus`: String (`Pending`, `Running`, `Completed`, `Failed`, `Cancelled`)
- `currentTask`: String
- `taskResults`: Array of Objects
  - `taskId`: String
  - `taskName`: String
  - `toolUsed`: String
  - `status`: String (`success`, `failed`, `skipped`)
  - `outputData`: Mixed
  - `durationMs`: Number
  - `executedAt`: Date
- `validationResults`: Object
  - `isValid`: Boolean
  - `checksPerformed`: Array of Objects
  - `missingFields`: Array of Strings
  - `discrepancies`: Array of Strings
- `finalReport`: Object
  - `summary`: String
  - `markdownContent`: String
  - `tables`: Array of Objects
  - `recommendations`: Array of Strings
  - `generatedAt`: Date
- `errorDetails`: Object
- `startedAt`: Date
- `completedAt`: Date
- `durationMs`: Number
- `createdAt`: Date
