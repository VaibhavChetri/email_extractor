# Google Cloud Setup Guide for Email-to-LLM Pipeline

This guide walks through setting up Google Cloud services needed for
production Gmail push notifications.

> **Note**: This is only needed for production. In development, use `DUMMY_MODE=true`.

---

## 1. Create a Google Cloud Project

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project (e.g., `email-llm-pipeline`)
3. Note the **Project ID** — set as `GOOGLE_CLOUD_PROJECT_ID`

## 2. Enable APIs

Enable the following APIs in **APIs & Services → Library**:

- **Gmail API**
- **Cloud Pub/Sub API**

## 3. Create OAuth2 Credentials

1. Go to **APIs & Services → Credentials**
2. Click **Create Credentials → OAuth client ID**
3. Application type: **Desktop app** (for initial token generation)
4. Download the JSON file
5. Set the JSON content as `GMAIL_CREDENTIALS_JSON` env var

## 4. Generate OAuth Token

```bash
# Install Google Auth library
pip install google-auth-oauthlib

# Run the auth flow (opens browser)
python -c "
from google_auth_oauthlib.flow import InstalledAppFlow
flow = InstalledAppFlow.from_client_secrets_file(
    'credentials.json',
    scopes=['https://www.googleapis.com/auth/gmail.readonly']
)
creds = flow.run_local_server(port=0)
print(creds.to_json())
"
```

Save the output JSON as `GMAIL_TOKEN_JSON` env var.

## 5. Create Pub/Sub Topic

```bash
# Create topic
gcloud pubsub topics create gmail-notifications

# Grant Gmail permission to publish
gcloud pubsub topics add-iam-policy-binding gmail-notifications \
  --member="serviceAccount:gmail-api-push@system.gserviceaccount.com" \
  --role="roles/pubsub.publisher"
```

Set the full topic name as `GOOGLE_PUBSUB_TOPIC`:
```
projects/YOUR_PROJECT_ID/topics/gmail-notifications
```

## 6. Create Pub/Sub Push Subscription

```bash
gcloud pubsub subscriptions create gmail-push \
  --topic=gmail-notifications \
  --push-endpoint=https://YOUR_DOMAIN/api/v1/gmail-webhook \
  --ack-deadline=10
```

Set subscription name as `GOOGLE_PUBSUB_SUBSCRIPTION`.

## 7. Register Gmail Watch

```bash
# From project root
python scripts/setup_gmail_watch.py
```

## 8. Production Environment Variables

```bash
DUMMY_MODE=false
GOOGLE_CLOUD_PROJECT_ID=your-project-id
GOOGLE_PUBSUB_TOPIC=projects/your-project-id/topics/gmail-notifications
GOOGLE_PUBSUB_SUBSCRIPTION=projects/your-project-id/subscriptions/gmail-push
GMAIL_CREDENTIALS_JSON='{"installed":{"client_id":"..."}}'
GMAIL_TOKEN_JSON='{"token":"...","refresh_token":"..."}'
GMAIL_USER_EMAIL=your-email@gmail.com
LLM_API_KEY=your-deepseek-api-key
```

## Troubleshooting

| Issue | Solution |
|-------|----------|
| 403 on Gmail API | Check OAuth scopes include `gmail.readonly` |
| Pub/Sub not receiving | Verify topic IAM policy includes `gmail-api-push` |
| Watch expired | Run `setup_gmail_watch.py` or wait for Celery Beat |
| Webhook not triggering | Verify push subscription endpoint is publicly accessible |
| Token expired | Re-run OAuth flow to generate new token |
