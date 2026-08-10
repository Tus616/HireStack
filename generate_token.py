import argparse
import json
import webbrowser
from pathlib import Path
from google_auth_oauthlib.flow import InstalledAppFlow
from backend.tools.google_oauth import GOOGLE_API_SCOPES

BASE_DIR = Path(__file__).resolve().parent

def main():
    parser = argparse.ArgumentParser(description="Create token.json for Gmail, Google Docs, and Google Drive tools.")
    parser.add_argument("--credentials", default="credentials.json")
    parser.add_argument("--token", default="token.json")
    parser.add_argument("--no-browser", action="store_true", help="Print the auth URL instead of opening a browser.")
    args = parser.parse_args()

    credentials_path = Path(args.credentials)
    token_path = Path(args.token)
    if not credentials_path.is_absolute():
        credentials_path = BASE_DIR / credentials_path
    if not token_path.is_absolute():
        token_path = BASE_DIR / token_path

    client_config = json.loads(credentials_path.read_text(encoding="utf-8"))
    redirect_uris = client_config.get("web", {}).get("redirect_uris", [])
    backend_callback = "http://localhost:8000/auth/google/callback"
    if client_config.get("web") and backend_callback in redirect_uris:
        setup_url = "http://localhost:8000/auth/google/start"
        print("This credentials.json is a Web OAuth client.")
        print("Keep the backend running, then open this URL to create token.json:")
        print(setup_url)
        if not args.no_browser:
            webbrowser.open(setup_url)
        return

    flow = InstalledAppFlow.from_client_secrets_file(str(credentials_path), GOOGLE_API_SCOPES)
    if args.no_browser:
        auth_url, _ = flow.authorization_url(prompt="consent", access_type="offline")
        print("Open this URL and approve access:")
        print(auth_url)
        code = input("Paste the authorization code here: ").strip()
        flow.fetch_token(code=code)
    else:
        flow.run_local_server(port=0, prompt="consent", access_type="offline")
    creds = flow.credentials

    token_path.write_text(creds.to_json(), encoding="utf-8")
    print(f"Token saved successfully to {token_path}")

if __name__ == "__main__":
    main()
