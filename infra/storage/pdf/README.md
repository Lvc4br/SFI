# Private PDF object storage policy

These are templates only. They are not applied to any bucket or cloud account by this repository change.

## Required bucket controls

- Enable S3 Block Public Access at account and bucket level.
- Enable bucket-owner-enforced object ownership; do not use ACLs.
- Apply `bucket-policy.json` to deny non-TLS requests and uploads to `users/*` without SSE-S3 AES256.
- Enable Block Public Access at account and bucket level; the bucket policy does not replace this control.
- Apply `lifecycle.json` to the private bucket. Current API metadata sets a logical expiry at 30 days; the worker cleanup marks expired rows after successful `DeleteObject`. Lifecycle is the backstop for storage objects with no corresponding database row.
- If bucket versioning is enabled, the lifecycle rule also expires noncurrent versions after 30 days.
- Restrict network access to the private storage endpoint where the provider supports it.

## Credentials

- Attach `api-policy.json` only to the API storage identity. It needs `PutObject` and `DeleteObject` on `users/*`; DELETE is only used to compensate a known database integrity conflict.
- Attach `worker-policy.json` only to the worker storage identity. It needs `GetObject` and `DeleteObject` on `users/*`; DELETE is used only after the database RLS cleanup policy exposes an expired, unreferenced object.
- Neither identity requires `ListBucket`, bucket administration, public access, or access to another prefix.
- Never pass either identity's credentials to the PDF parser container or sandbox service.

Replace `<BUCKET_NAME>` with the actual bucket name before applying. Review provider compatibility, versioning behavior, lifecycle timing, and IAM policy evaluation before production. No bucket was accessed or configured by this change.
