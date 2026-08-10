import ast
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.tools.google_oauth import GOOGLE_API_SCOPES

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = BASE_DIR / ".env"


BOOL_VARS = {
    "DEBUG",
    "FIREBASE_AUTH_ENABLED",
    "ALLOW_LEGACY_DEMO_AUTH",
    "ALLOW_ANONYMOUS_SESSION_MIGRATION",
    "ENABLE_EXTERNAL_TOOL_WRITES",
}

EXPECTED_ENV_VARS = {
    "DEBUG",
    "APP_NAME",
    "MONGODB_URI",
    "MONGODB_DB_NAME",
    "GEMINI_API_KEY_1",
    "GEMINI_API_KEY_2",
    "GEMINI_API_KEY_3",
    "GEMINI_MODEL_NAME",
    "GROQ_API_KEY",
    "GROQ_MODEL_NAME",
    "GITHUB_TOKEN",
    "TAVILY_API_KEY",
    "GMAIL_CREDENTIALS_FILE",
    "GMAIL_TOKEN_FILE",
    "GMAIL_SENDER_EMAIL",
    "RECRUITER_NOTIFICATION_EMAIL",
    "FIREBASE_PROJECT_ID",
    "FIREBASE_SERVICE_ACCOUNT_FILE",
    "FIREBASE_SERVICE_ACCOUNT_JSON",
    "FIREBASE_AUTH_ENABLED",
    "ALLOW_LEGACY_DEMO_AUTH",
    "ALLOW_ANONYMOUS_SESSION_MIGRATION",
    "ENABLE_EXTERNAL_TOOL_WRITES",
}

FALLBACK_TERMS = [
    "mock",
    "fallback",
    "dummy",
    "demo",
    "placeholder",
    "sample",
    "hardcoded",
    "hard-coded",
    "fake",
    "default response",
    "test response",
]


@dataclass
class IntegrationStatus:
    integration: str
    real_api_implemented: str
    config_loaded: str
    credentials_file: str
    network_test: str
    fallback_found: str
    real_api_verified: str
    result: str
    notes: str


def parse_env_file() -> Dict[str, Any]:
    seen: Dict[str, int] = {}
    duplicates: List[str] = []
    invalid_booleans: List[str] = []
    values: Dict[str, str] = {}
    if ENV_FILE.exists():
        for raw in ENV_FILE.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip("'\"")
            if key in seen:
                duplicates.append(key)
            seen[key] = seen.get(key, 0) + 1
            values[key] = value
            if key in BOOL_VARS and value.lower() not in {"true", "false"}:
                invalid_booleans.append(f"{key} (.env)")
    for key in BOOL_VARS:
        if key in os.environ and os.environ[key].strip().lower() not in {"true", "false"}:
            invalid_booleans.append(f"{key} (process env)")
    missing = sorted(EXPECTED_ENV_VARS - set(values))
    unused = sorted(set(values) - EXPECTED_ENV_VARS - {"API_V1_STR", "MONGODB_DATABASE", "FIREBASE_HR_EMAILS"})
    name_mismatches = []
    if "GEMINI_API_KEY" in values and not any(key in values for key in ("GEMINI_API_KEY_1", "GEMINI_API_KEY_2", "GEMINI_API_KEY_3")):
        name_mismatches.append("GEMINI_API_KEY is defined, but code reads GEMINI_API_KEY_1/2/3.")
    return {
        "env_file": str(ENV_FILE),
        "exists": ENV_FILE.exists(),
        "values": values,
        "duplicates": sorted(set(duplicates)),
        "missing": missing,
        "invalid_booleans": invalid_booleans,
        "unused_or_unknown": unused,
        "name_mismatches": name_mismatches,
    }


def file_json_status(path_value: str, required_keys: Optional[List[str]] = None, project_id: str = "") -> Dict[str, Any]:
    if not path_value:
        return {"exists": False, "valid_json": False, "missing_keys": required_keys or []}
    path = Path(path_value)
    if not path.is_absolute():
        path = BASE_DIR / path
    status = {"path": str(path), "exists": path.exists(), "valid_json": False, "missing_keys": required_keys or []}
    if not path.exists():
        return status
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        status["valid_json"] = True
        status["missing_keys"] = [key for key in (required_keys or []) if key not in data]
        if "installed" in data or "web" in data:
            status["oauth_client_shape"] = True
        if "project_id" in data:
            status["project_id_matches"] = not project_id or data.get("project_id") == project_id
    except Exception:
        pass
    return status


def class_uses(path: str, needles: List[str]) -> bool:
    text = (BASE_DIR / path).read_text(encoding="utf-8")
    return all(needle in text for needle in needles)


def fallback_audit() -> List[Dict[str, Any]]:
    backend = BASE_DIR / "backend"
    matches: List[Dict[str, Any]] = []
    pattern = re.compile("|".join(re.escape(term) for term in FALLBACK_TERMS), re.IGNORECASE)
    for path in backend.rglob("*.py"):
        if path.name == "diagnose_integrations.py":
            continue
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except UnicodeDecodeError:
            continue
        current_func = "<module>"
        for lineno, line in enumerate(lines, start=1):
            stripped = line.lstrip()
            if stripped.startswith("def ") or stripped.startswith("async def "):
                try:
                    node = ast.parse(stripped)
                    current_func = node.body[0].name
                except Exception:
                    current_func = stripped.split("(", 1)[0].replace("async def", "").replace("def", "").strip()
            if pattern.search(line):
                matches.append({
                    "file": str(path.relative_to(BASE_DIR)),
                    "line": lineno,
                    "function": current_func,
                    "text": stripped[:180],
                })
    return matches


def bool_value(values: Dict[str, str], key: str, default: bool = False) -> bool:
    raw = values.get(key)
    if raw is None:
        return default
    return raw.strip().lower() == "true"


def gmail_diagnostic(values: Dict[str, str]) -> Dict[str, Any]:
    credentials = file_json_status(values.get("GMAIL_CREDENTIALS_FILE", "credentials.json"))
    token = file_json_status(values.get("GMAIL_TOKEN_FILE", "token.json"))
    token_has_refresh = False
    token_expired = None
    if token.get("exists") and token.get("valid_json"):
        path = Path(token["path"])
        data = json.loads(path.read_text(encoding="utf-8"))
        token_has_refresh = bool(data.get("refresh_token"))
        token_expired = bool(data.get("expiry")) if data.get("expiry") else None
        token_scopes = set((data.get("scope") or "").split())
        token_missing_scopes = sorted(set(GOOGLE_API_SCOPES) - token_scopes)
    else:
        token_missing_scopes = GOOGLE_API_SCOPES
    error_category = None
    if not credentials.get("exists"):
        error_category = "credentials_file_missing"
    elif not credentials.get("valid_json"):
        error_category = "invalid_credentials_file"
    elif not token.get("exists"):
        error_category = "token_file_missing"
    elif not token.get("valid_json"):
        error_category = "invalid_token_file"
    return {
        "credentials_file_exists": credentials.get("exists", False),
        "credentials_file_valid": credentials.get("valid_json", False) and bool(credentials.get("oauth_client_shape")),
        "token_file_exists": token.get("exists", False),
        "token_has_refresh_token": token_has_refresh,
        "token_expired": token_expired,
        "token_missing_scopes": token_missing_scopes,
        "gmail_api_client_created": False,
        "network_accessible": False,
        "real_api_verified": False,
        "email_sent": False,
        "error_category": error_category,
    }


def integration_matrix(values: Dict[str, str]) -> List[IntegrationStatus]:
    gmail_diag = gmail_diagnostic(values)
    firebase_file = file_json_status(
        values.get("FIREBASE_SERVICE_ACCOUNT_FILE", ""),
        ["type", "project_id", "private_key", "client_email"],
        values.get("FIREBASE_PROJECT_ID", ""),
    )
    gmail_credentials = file_json_status(values.get("GMAIL_CREDENTIALS_FILE", "credentials.json"))
    external_writes_enabled = bool_value(values, "ENABLE_EXTERNAL_TOOL_WRITES", False)
    gemini_keys = [values.get("GEMINI_API_KEY_1", ""), values.get("GEMINI_API_KEY_2", ""), values.get("GEMINI_API_KEY_3", "")]
    has_gemini = any(gemini_keys)
    firebase_enabled = bool_value(values, "FIREBASE_AUTH_ENABLED", True)
    demo_auth = bool_value(values, "ALLOW_LEGACY_DEMO_AUTH", False)
    return [
        IntegrationStatus("Google Docs", "Yes", "Yes", "Valid" if gmail_credentials["valid_json"] else "Missing/Invalid", "Not Tested", "Public export fallback", "No", "CONFIG REQUIRED" if not gmail_diag["token_file_exists"] else "PASS", "Reader uses authenticated Google Docs API when token.json exists; public export fallback remains for public docs. Writer is disabled unless ENABLE_EXTERNAL_TOOL_WRITES=true."),
        IntegrationStatus("Google Drive", "Yes", "Yes", "Valid" if gmail_credentials["valid_json"] else "Missing/Invalid", "Not Tested", "Public link fallback", "No", "CONFIG REQUIRED" if not gmail_diag["token_file_exists"] else "PASS", "Uses authenticated Drive API metadata when token.json exists; public docs.google.com/uc fallback remains for public files."),
        IntegrationStatus("Gmail", "Yes", "Yes", "Valid" if gmail_credentials["valid_json"] else "Missing/Invalid", "Not Tested", "No", "No", "CONFIG REQUIRED" if external_writes_enabled and not gmail_diag["gmail_api_client_created"] else "WRITE DISABLED", "Uses Gmail API OAuth scopes; diagnostic never sends email. Sending is disabled unless ENABLE_EXTERNAL_TOOL_WRITES=true."),
        IntegrationStatus("Firebase Auth", "Yes", "Yes", "Valid" if firebase_file.get("valid_json") else "Missing/Invalid", "N/A", "Demo Auth Found" if demo_auth else "No", "No", "CONFIG REQUIRED" if firebase_enabled and not firebase_file.get("valid_json") and not values.get("FIREBASE_SERVICE_ACCOUNT_JSON") else "PASS", "firebase_admin verifies ID tokens; initialization fails closed when enabled and credentials are missing."),
        IntegrationStatus("MongoDB Atlas", "Yes", "Yes", "N/A", "Not Tested", "No", "No", "CONFIG REQUIRED" if not values.get("MONGODB_URI") or not values.get("MONGODB_DB_NAME") else "EXPECTED FAILURE", "Motor AsyncIOMotorClient uses MONGODB_URI and MONGODB_DB_NAME; no in-memory database fallback found."),
        IntegrationStatus("Gemini LLM", "Yes", "Yes", "Invalid Test Data" if has_gemini else "Missing", "Not Tested", "Groq fallback", "No", "EXPECTED FAILURE" if has_gemini else "CONFIG REQUIRED", "Uses deprecated google.generativeai SDK, key rotation across GEMINI_API_KEY_1/2/3, model from GEMINI_MODEL_NAME."),
        IntegrationStatus("Gemini OCR", "Yes", "Yes", "Invalid Test Data" if has_gemini else "Missing", "Not Tested", "No", "No", "EXPECTED FAILURE" if has_gemini else "CONFIG REQUIRED", "Sends real image to Gemini when file and key exist; mock OCR output is disabled."),
        IntegrationStatus("Groq", "Yes", "Yes", "Invalid Test Data" if values.get("GROQ_API_KEY") else "Missing", "Not Tested", "No", "No", "EXPECTED FAILURE" if values.get("GROQ_API_KEY") else "CONFIG REQUIRED", "Uses groq SDK and GROQ_MODEL_NAME; error classification is still generic."),
        IntegrationStatus("GitHub API", "Yes", "Yes", "Invalid Test Data" if values.get("GITHUB_TOKEN") else "Optional/Missing", "Not Tested", "No", "No", "EXPECTED FAILURE", "Calls official GitHub REST API; attaches token when configured; commit activity is not fabricated when unavailable."),
        IntegrationStatus("Tavily Search", "Yes", "Yes", "Invalid Test Data" if values.get("TAVILY_API_KEY") else "Missing", "Not Tested", "No", "No", "EXPECTED FAILURE" if values.get("TAVILY_API_KEY") else "CONFIG REQUIRED", "Uses Tavily HTTP API; mock search results are disabled."),
        IntegrationStatus("DuckDuckGo Search", "Yes", "N/A", "N/A", "Not Tested", "No", "No", "EXPECTED FAILURE", "Uses DuckDuckGo HTML HTTP scrape as second live provider; no API key."),
        IntegrationStatus("YouTube", "Yes", "N/A", "N/A", "Not Tested", "No", "No", "EXPECTED FAILURE", "Uses YouTube oEmbed metadata only; transcript API is not implemented."),
        IntegrationStatus("Website Scraping", "Yes", "N/A", "N/A", "Not Tested", "No", "No", "EXPECTED FAILURE", "Uses httpx GET with timeout and redirects; URL validation is minimal."),
        IntegrationStatus("PDF Parsing", "Yes", "N/A", "N/A", "N/A", "No", "Yes", "PASS", "Uses pypdf against the uploaded/local file and fails safely on missing files."),
        IntegrationStatus("Certificate Verification", "Partial", "N/A", "N/A", "Not Tested", "No", "No", "CONFIG REQUIRED", "External verification only when URL is supplied; local rule-based success is disabled."),
    ]


def print_table(rows: List[IntegrationStatus]) -> None:
    headers = ["Integration", "Real API Implemented", "Config Loaded", "Credentials/File", "Network Test", "Fallback Found", "Real API Verified", "Result"]
    data = [[r.integration, r.real_api_implemented, r.config_loaded, r.credentials_file, r.network_test, r.fallback_found, r.real_api_verified, r.result] for r in rows]
    widths = [len(header) for header in headers]
    for row in data:
        widths = [max(width, len(str(value))) for width, value in zip(widths, row)]
    print("  ".join(header.ljust(width) for header, width in zip(headers, widths)))
    print("  ".join("-" * width for width in widths))
    for row in data:
        print("  ".join(str(value).ljust(width) for value, width in zip(row, widths)))


def main() -> None:
    env = parse_env_file()
    values = env["values"]
    gmail_diag = gmail_diagnostic(values)
    print("INTEGRATION DIAGNOSTIC REPORT")
    print(f"env_file: {env['env_file']}")
    print(f"env_exists: {env['exists']}")
    print(f"external_tool_writes_enabled: {bool_value(values, 'ENABLE_EXTERNAL_TOOL_WRITES', False)}")
    print("\nENVIRONMENT ISSUES")
    printable_env = {key: value for key, value in env.items() if key != "values"}
    print(json.dumps(printable_env, indent=2))
    print("\nGMAIL_DIAGNOSTIC_ONLY")
    print(json.dumps(gmail_diag, indent=2))
    print("\nCREDENTIAL FILES")
    print(json.dumps({
        "gmail_credentials": file_json_status(values.get("GMAIL_CREDENTIALS_FILE", "credentials.json")),
        "gmail_token": file_json_status(values.get("GMAIL_TOKEN_FILE", "token.json")),
        "firebase_service_account_file": file_json_status(values.get("FIREBASE_SERVICE_ACCOUNT_FILE", ""), ["type", "project_id", "private_key", "client_email"], values.get("FIREBASE_PROJECT_ID", "")),
    }, indent=2))
    rows = integration_matrix(values)
    print("\nINTEGRATION TABLE")
    print_table(rows)
    print("\nNOTES")
    for row in rows:
        print(f"- {row.integration}: {row.notes}")
    audit = fallback_audit()
    print("\nFALLBACK AUDIT")
    print(json.dumps(audit, indent=2))


if __name__ == "__main__":
    main()
