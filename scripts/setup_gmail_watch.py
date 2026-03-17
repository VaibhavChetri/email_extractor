#!/usr/bin/env python3
"""
One-time script to register Gmail push notification watch.

This sets up the Gmail API to send push notifications to your
Google Cloud Pub/Sub topic whenever new emails arrive.

Prerequisites:
  1. Google Cloud project with Pub/Sub API enabled
  2. Gmail API enabled
  3. OAuth2 credentials configured
  4. Pub/Sub topic created and granted publish permission to Gmail

Usage:
  python scripts/setup_gmail_watch.py

Environment variables required:
  - GMAIL_CREDENTIALS_JSON or GMAIL_TOKEN_JSON
  - GOOGLE_PUBSUB_TOPIC
  - GMAIL_USER_EMAIL (default: 'me')

The watch expires after 7 days and is automatically renewed
by the Celery Beat scheduler (every 6 days).
"""

import json
import os
import sys

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main():
    print("=" * 60)
    print("Gmail Push Notification Watch Setup")
    print("=" * 60)

    # Load settings
    from app.core.config import get_settings
    settings = get_settings()

    if settings.is_dummy_mode:
        print("\n⚠ DUMMY_MODE is enabled. Set DUMMY_MODE=false for production setup.")
        print("Running in dummy mode for testing...\n")

    # Initialize Gmail service
    from app.services.gmail_service import get_gmail_service
    gmail = get_gmail_service()

    print(f"Gmail User: {settings.gmail_user_email}")
    print(f"Pub/Sub Topic: {settings.google_pubsub_topic or '(not set)'}")
    print(f"Dummy Mode: {settings.is_dummy_mode}")
    print()

    # Register watch
    try:
        response = gmail.setup_watch()
        print("✅ Watch registered successfully!")
        print(f"   History ID: {response.get('historyId')}")
        print(f"   Expiration: {response.get('expiration')}")
        print()
        print("The watch will expire in ~7 days.")
        print("Celery Beat is configured to renew it every 6 days automatically.")
    except Exception as e:
        print(f"\n❌ Failed to register watch: {e}")
        print("\nTroubleshooting:")
        print("1. Check GMAIL_TOKEN_JSON is set with valid OAuth2 token")
        print("2. Check GOOGLE_PUBSUB_TOPIC is set correctly")
        print("3. Ensure Gmail API is enabled in your GCP project")
        print("4. Ensure Pub/Sub topic grants 'gmail-api-push@system.gserviceaccount.com'")
        print("   the Publisher role")
        sys.exit(1)


if __name__ == "__main__":
    main()
