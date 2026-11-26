# REST API Documentation

## Base URL
`/api` (Express Gateway)

---

## Authentication Endpoints

### `POST /api/auth/register`
- **Body**: `{ "name": "...", "email": "...", "password": "..." }`
- **Response**: `{ "user": { ... }, "token": "..." }`

### `POST /api/auth/login`
- **Body**: `{ "email": "...", "password": "..." }`
- **Response**: `{ "user": { ... }, "token": "..." }`

### `GET /api/auth/me`
- **Headers**: `Authorization: Bearer <token>`
- **Response**: `{ "user": { ... } }`

---

## Workflow Endpoints

### `GET /api/workflows`
- List user's workflows with pagination and status filters.

### `POST /api/workflows`
- Create a new workflow. Accepts multipart form data with optional CSV file.

### `GET /api/workflows/:id`
- Retrieve workflow details. Validates user ownership.

### `PUT /api/workflows/:id`
- Update workflow title or description.

### `DELETE /api/workflows/:id`
- Delete workflow and associated execution records.

---

## Execution Endpoints

### `POST /api/workflows/:id/plan`
- Triggers Planner Agent via internal AI service. Sets workflow status to `Awaiting Approval`.

### `POST /api/workflows/:id/approve`
- Records user approval for the generated execution plan.

### `POST /api/workflows/:id/execute`
- Executes the approved plan. Requires prior approval.

### `GET /api/executions`
- List user's execution history.

### `GET /api/executions/:id`
- Get detailed execution trace, tool outputs, and generated report.

---

## Dashboard Endpoints

### `GET /api/dashboard/stats`
- Returns count of total, successful, failed, and pending executions.

### `GET /api/dashboard/recent-activity`
- Returns recent workflow runs for the authenticated user.
