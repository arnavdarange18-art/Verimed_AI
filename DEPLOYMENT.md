# Deploy VeriMed AI

## Neon

Create a dedicated PostgreSQL project in Singapore and apply [the initial schema](sql/001_initial.sql) using a direct connection. Use the pooled connection as `DATABASE_URL` for the Vercel application and the inference worker. Start with an empty database for smoke testing.

## Vercel

Import the root of the GitHub repository as a Flask project. Set `DATABASE_URL` and a randomly generated `FLASK_SECRET_KEY` as server-side environment variables. Verify that `/api/health` returns `{"status":"ok","database":"postgresql"}`. 

## Inference

Build the Docker image from a complete Git LFS checkout. Run `git lfs pull` before starting the Docker build. Building the image seeds ChromaDB using the tracked dataset and fetches the sentence embedding model. The first verification and OCR requests may need to download additional models.

The container requires `DATABASE_URL`, `GROQ_API_KEY`, and `INFERENCE_SHARED_KEY`. Set `INFERENCE_URL` to its HTTPS base URL on Vercel and set the same `INFERENCE_SHARED_KEY` on both services. Redeploy the Vercel preview after configuring these variables.

In a restricted preview, verify the checker with sample claims, a sample screenshot, and a synthetic Health Passport. Confirm that a second account cannot download the first account’s sample upload. Keep preview data synthetic. The existing public emergency link and global claim-history features are designed for demonstration.
