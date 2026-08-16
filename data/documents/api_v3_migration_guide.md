# API v2 to v3 Migration Guide

> [!WARNING]
> This document outlines the breaking changes introduced in our Customer API v3 and how to migrate your integrations. **API v2 will be permanently sunset on December 31, 2026.**

## Breaking Changes

| Feature | API v2 | API v3 | Notes |
| :--- | :--- | :--- | :--- |
| **Authentication** | Basic Auth with username and password. | OAuth 2.0 Bearer tokens. | Basic Auth is completely removed. Retrieve a token from `/v3/auth/token` using your Client ID and Client Secret. |
| **Pagination** | `page` and `limit` query parameters. | Cursor-based pagination. | You must pass the `cursor` query parameter (received from the `next_cursor` field in the previous response). The `limit` parameter is now called `per_page`. |
| **User Payload Structure** | `"name": "Jane Doe"` | `"first_name": "Jane", "last_name": "Doe"` | The `name` field has been split. |
| **Rate Limiting** | 1000 requests/minute per IP. | 500 requests/minute per **Client ID**. | Exceeding this will return a `429 Too Many Requests` with a `Retry-After` header. |

## Migration Steps

> [!TIP]
> We recommend starting your migration process as early as possible to ensure ample time for testing.

1. Generate an OAuth Client ID in the Developer Portal.
2. Update your authentication middleware to fetch and cache the Bearer token.
3. Update all `/users` endpoints to parse `first_name` and `last_name`.
4. Run your test suite against the Sandbox environment (`https://sandbox.api.company.com/v3`).
5. Deploy to production before the December deadline.
