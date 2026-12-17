# Backend API Contracts (`/api/v1`)

All protected endpoints require `Authorization: Bearer <jwt_token>`. Cross-user resource lookups return `404 resource_not_found` to avoid existence leakage.

## Authentication (`/api/v1/auth`)

- `POST /api/v1/auth/register` -> `201 Created` (`AuthTokenDTO`)
- `POST /api/v1/auth/login` -> `200 OK` (`AuthTokenDTO`)
- `GET /api/v1/auth/me` -> `200 OK` (`UserDTO`)
- `PATCH /api/v1/auth/me` -> `200 OK` (`UserDTO`, updates `display_name` / `timezone`)

## Tasks (`/api/v1/tasks`)

- `GET /api/v1/tasks?status=&priority=&search=&limit=&offset=` -> `200 OK` (`list[TaskDTO]`)
- `POST /api/v1/tasks` -> `201 Created` (`TaskDTO`)
- `GET /api/v1/tasks/{task_id}` -> `200 OK` (`TaskDTO`)
- `PATCH /api/v1/tasks/{task_id}` -> `200 OK` (`TaskDTO`)
- `POST /api/v1/tasks/{task_id}/complete` -> `200 OK` (`TaskDTO`)
- `DELETE /api/v1/tasks/{task_id}` -> `204 No Content`

## Reminders (`/api/v1/reminders`)

- `GET /api/v1/reminders?status=&limit=&offset=` -> `200 OK` (`list[ReminderDTO]`)
- `POST /api/v1/reminders` -> `201 Created` (`ReminderDTO`)
- `GET /api/v1/reminders/{reminder_id}` -> `200 OK` (`ReminderDTO`)
- `PATCH /api/v1/reminders/{reminder_id}` -> `200 OK` (`ReminderDTO`)
- `POST /api/v1/reminders/{reminder_id}/cancel` -> `200 OK` (`ReminderDTO`)

## Memories (`/api/v1/memories`) & Dashboard (`/api/v1/dashboard`)

- `GET /api/v1/memories?query=&category=&limit=` -> `200 OK` (`list[MemoryDTO]`)
- `POST /api/v1/memories` -> `201 Created` (`MemoryDTO`, requires explicit `consent_metadata.consented=true`)
- `DELETE /api/v1/memories/{memory_id}` -> `204 No Content`
- `GET /api/v1/dashboard` -> `200 OK` (`DashboardSummaryDTO`)
