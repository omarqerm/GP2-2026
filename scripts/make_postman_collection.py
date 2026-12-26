"""Build the Postman collection in docs/postman from the real API schemas, so its JSON checks
always match the code. Run: uv run python scripts/make_postman_collection.py"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from cv_agent.agent.schemas import SECTION_SCHEMAS, CandidateProfile
from cv_agent.api.schemas.accounts import TokenOut
from cv_agent.api.schemas.analyses import AnalysisAccepted, AnalysisOut
from cv_agent.config import SECTIONS, sections_for

OUT = Path(__file__).resolve().parents[1] / "docs" / "postman"
CV_TEXT = (Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "cv_en.txt").read_text(
    encoding="utf-8"
)


def schema(model: Any) -> dict[str, Any]:
    return model.model_json_schema(mode="serialization")


SCHEMAS = {
    "token": schema(TokenOut),
    "accepted": schema(AnalysisAccepted),
    "analysis": schema(AnalysisOut),
    "profile": schema(CandidateProfile),
    "sections": {name: schema(SECTION_SCHEMAS[name]) for name in SECTIONS},
}


def script(lines: list[str]) -> list[dict[str, Any]]:
    return [{"listen": "test", "script": {"type": "text/javascript", "exec": lines}}]


def prerequest(lines: list[str]) -> dict[str, Any]:
    return {"listen": "prerequest", "script": {"type": "text/javascript", "exec": lines}}


def url(path: str, query: dict[str, str] | None = None) -> dict[str, Any]:
    raw = "{{baseUrl}}" + path
    parts = [p for p in path.split("?")[0].split("/") if p]
    out: dict[str, Any] = {"raw": raw, "host": ["{{baseUrl}}"], "path": parts}
    if query:
        out["raw"] += "?" + "&".join(f"{k}={v}" for k, v in query.items())
        out["query"] = [{"key": k, "value": v} for k, v in query.items()]
    return out


def request(
    name: str,
    method: str,
    path: str,
    *,
    tests: list[str],
    auth: str | None = "session",
    body: Any = None,
    query: dict[str, str] | None = None,
    pre: list[str] | None = None,
    description: str = "",
) -> dict[str, Any]:
    headers: list[dict[str, str]] = []
    if auth == "session":
        headers.append({"key": "Authorization", "value": "Bearer {{sessionToken}}"})
    elif auth == "admin":
        headers.append({"key": "X-API-Key", "value": "{{adminApiKey}}"})
    elif auth == "integrator":
        headers.append({"key": "X-API-Key", "value": "{{integratorKey}}"})
    req: dict[str, Any] = {"method": method, "header": headers, "url": url(path, query)}
    if description:
        req["description"] = description
    if body is not None:
        headers.append({"key": "Content-Type", "value": "application/json"})
        req["body"] = {"mode": "raw", "raw": json.dumps(body, indent=2, ensure_ascii=False)}
    events = script(tests)
    if pre:
        events.append(prerequest(pre))
    return {"name": name, "event": events, "request": req}


STATUS = 'pm.test("status is {code}", () => pm.response.to.have.status({code}));'
JSON_OK = 'pm.test("answers JSON", () => pm.response.to.be.json);'


def status(code: int) -> str:
    return STATUS.format(code=code)


def valid(schema_expr: str, what: str, target: str = "pm.response.json()") -> list[str]:
    return [
        f'pm.test("{what} matches the API schema", () => {{',
        "  const schemas = JSON.parse(pm.collectionVariables.get('schemas'));",
        "  const ajv = new (require('ajv'))({ allErrors: true, strict: false });",
        f"  const ok = ajv.validate({schema_expr}, {target});",
        "  pm.expect(ok, ajv.errorsText()).to.be.true;",
        "});",
    ]


health = {
    "name": "1. Health",
    "item": [
        request("Liveness", "GET", "/healthz", auth=None, tests=[status(200), JSON_OK]),
        request(
            "Readiness (database)",
            "GET",
            "/readyz",
            auth=None,
            tests=[
                status(200),
                'pm.test("database is ok", () => '
                'pm.expect(pm.response.json().checks.database).to.eql("ok"));',
            ],
        ),
    ],
}

auth = {
    "name": "2. Accounts",
    "item": [
        request(
            "Register an HR manager",
            "POST",
            "/auth/register",
            auth=None,
            pre=["pm.collectionVariables.set('email', `postman.${Date.now()}@example.com`);"],
            body={
                "first_name": "Postman",
                "last_name": "Tester",
                "email": "{{email}}",
                "password": "{{password}}",
                "role": "hr_manager",
                "company_name": "Test Co",
            },
            tests=[
                status(201),
                *valid("schemas.token", "token"),
                "const body = pm.response.json();",
                'pm.test("token is a session token", () => '
                "pm.expect(body.access_token).to.match(/^sess_/));",
                'pm.test("role is hr_manager", () => pm.expect(body.role).to.eql("hr_manager"));',
                "pm.collectionVariables.set('sessionToken', body.access_token);",
            ],
        ),
        request(
            "Register again with the same email is refused",
            "POST",
            "/auth/register",
            auth=None,
            body={
                "first_name": "Postman",
                "last_name": "Tester",
                "email": "{{email}}",
                "password": "{{password}}",
            },
            tests=[
                status(409),
                'pm.test("error code email_taken", () => '
                'pm.expect(pm.response.json().error.code).to.eql("email_taken"));',
            ],
        ),
        request(
            "Register with a short password is refused",
            "POST",
            "/auth/register",
            auth=None,
            body={"first_name": "A", "last_name": "B", "email": "x@example.com", "password": "123"},
            tests=[
                status(422),
                'pm.test("password is not echoed back", () => '
                'pm.expect(pm.response.text()).not.to.include("\\"123\\""));',
            ],
        ),
        request(
            "Wrong password",
            "POST",
            "/auth/login",
            auth=None,
            body={"email": "{{email}}", "password": "not-the-password"},
            tests=[status(401)],
        ),
        request(
            "Login",
            "POST",
            "/auth/login",
            auth=None,
            body={"email": "{{email}}", "password": "{{password}}"},
            tests=[
                status(200),
                *valid("schemas.token", "token"),
                "pm.collectionVariables.set('sessionToken', pm.response.json().access_token);",
            ],
        ),
        request(
            "Who am I",
            "GET",
            "/auth/me",
            tests=[
                status(200),
                'pm.test("signed in with a session", () => '
                'pm.expect(pm.response.json().auth).to.eql("session"));',
            ],
        ),
        request(
            "No token is refused",
            "GET",
            "/v1/analyses",
            auth=None,
            tests=[status(401)],
        ),
    ],
}

poll = [
    status(200),
    "const a = pm.response.json();",
    "const done = ['completed', 'partial', 'failed'].includes(a.status);",
    "const tries = Number(pm.collectionVariables.get('pollTries') || 0);",
    "if (pm.response.code === 200 && !done && tries < Number(pm.collectionVariables.get('maxPollTries'))) {",
    "  pm.collectionVariables.set('pollTries', tries + 1);",
    "  postman.setNextRequest(pm.info.requestName);",
    "  setTimeout(() => {}, Number(pm.collectionVariables.get('pollDelayMs')));",
    "} else {",
    *[
        "  " + line
        for line in [
            "pm.collectionVariables.set('pollTries', 0);",
            'pm.test("analysis finished", () => pm.expect(a.status).to.eql("completed"));',
            *valid("schemas.analysis", "analysis"),
            "if (a.profile) {",
            *["  " + line for line in valid("schemas.profile", "profile", "a.profile")],
            "}",
            "for (const [name, payload] of Object.entries(a.result)) {",
            "  pm.test(`section ${name} matches its schema`, () => {",
            "    const schemas = JSON.parse(pm.collectionVariables.get('schemas'));",
            "    const ajv = new (require('ajv'))({ allErrors: true, strict: false });",
            "    const { disclaimer, ...rest } = payload;",
            "    pm.expect(ajv.validate(schemas.sections[name], rest), ajv.errorsText()).to.be.true;",
            "  });",
            "}",
            "const ats = a.result.ats_score, salary = a.result.salary_estimate;",
            'pm.test("ATS score is 0-100", () => pm.expect(ats.overall_score).to.be.within(0, 100));',
            'pm.test("salary is in JOD and ordered", () => {',
            "  pm.expect(salary.currency).to.eql('JOD');",
            "  pm.expect(salary.monthly_gross_min).to.be.at.most(salary.monthly_gross_typical);",
            "  pm.expect(salary.monthly_gross_typical).to.be.at.most(salary.monthly_gross_max);",
            "});",
        ]
    ],
    "}",
]

analyses = {
    "name": "3. Analyses",
    "item": [
        request(
            "Start an analysis from text",
            "POST",
            "/v1/analyses/text",
            body={
                "text": CV_TEXT,
                "sections": list(sections_for("hr_manager")),  # the account made in part 2
                "job_description": "Senior Python backend engineer. FastAPI, PostgreSQL, "
                "Kubernetes, CI/CD.",
                "output_language": "en",
            },
            tests=[
                status(202),
                *valid("schemas.accepted", "accepted response"),
                "pm.collectionVariables.set('analysisId', pm.response.json().analysis_id);",
                "pm.collectionVariables.set('pollTries', 0);",
            ],
            description="Uses the fake provider in a few seconds, or Ollama in a few minutes.",
        ),
        request(
            "Wait for the analysis and check every section",
            "GET",
            "/v1/analyses/{{analysisId}}",
            tests=poll,
            description="Polls until the analysis is finished, then validates the whole result "
            "against the JSON schemas of the API.",
        ),
        request(
            "List my analyses",
            "GET",
            "/v1/analyses",
            query={"limit": "5"},
            tests=[
                status(200),
                'pm.test("my analysis is listed", () => pm.expect(pm.response.json().items'
                ".map(i => i.id)).to.include(pm.collectionVariables.get('analysisId')));",
            ],
        ),
        request(
            "Unknown section is refused",
            "POST",
            "/v1/analyses/text",
            body={"text": "Jane Doe, engineer", "sections": ["horoscope"]},
            tests=[status(422)],
        ),
        request(
            "Download one analysis (JSON)",
            "GET",
            "/v1/analyses/{{analysisId}}/export",
            query={"format": "json"},
            tests=[
                status(200),
                'pm.test("is a download", () => pm.expect(pm.response.headers.get('
                '"Content-Disposition")).to.include("attachment"));',
                *valid("schemas.analysis", "exported analysis"),
            ],
        ),
        request(
            "Candidates export (CSV)",
            "GET",
            "/v1/analyses/export",
            query={"format": "csv"},
            tests=[
                status(200),
                'pm.test("has the CSV header", () => pm.expect(pm.response.text())'
                '.to.include("analysis_id,created_at,status"));',
            ],
        ),
    ],
}

integrator = {
    "name": "4. Integrator API keys",
    "item": [
        request(
            "Register a developer",
            "POST",
            "/auth/register",
            auth=None,
            pre=["pm.collectionVariables.set('devEmail', `dev.${Date.now()}@example.com`);"],
            body={
                "first_name": "Dev",
                "last_name": "Tester",
                "email": "{{devEmail}}",
                "password": "{{password}}",
                "role": "integrator",
            },
            tests=[
                status(201),
                "pm.collectionVariables.set('devToken', pm.response.json().access_token);",
            ],
        ),
        {
            **request(
                "Create an API key",
                "POST",
                "/v1/me/api-keys",
                auth=None,
                body={"name": "Postman"},
                tests=[
                    status(201),
                    "const k = pm.response.json();",
                    'pm.test("key is shown once", () => pm.expect(k.key).to.match(/^cvk_/));',
                    "pm.collectionVariables.set('integratorKey', k.key);",
                    "pm.collectionVariables.set('integratorKeyId', k.id);",
                ],
            ),
        },
        request(
            "Use the key",
            "GET",
            "/v1/meta",
            auth="integrator",
            tests=[
                status(200),
                'pm.test("lists all sections", () => pm.expect(pm.response.json().sections)'
                f".to.eql({json.dumps(list(SECTIONS))}));",
            ],
        ),
        request(
            "A job seeker cannot export candidates",
            "GET",
            "/v1/analyses/export",
            auth="integrator",
            tests=[status(403)],
        ),
    ],
}
for item in integrator["item"]:
    if item["name"] == "Create an API key":
        item["request"]["header"].insert(
            0, {"key": "Authorization", "value": "Bearer {{devToken}}"}
        )
integrator["item"].append(
    {
        **request(
            "Revoke the key",
            "DELETE",
            "/v1/me/api-keys/{{integratorKeyId}}",
            auth=None,
            tests=[status(204)],
        ),
    }
)
integrator["item"][-1]["request"]["header"].insert(
    0, {"key": "Authorization", "value": "Bearer {{devToken}}"}
)
integrator["item"].append(
    request(
        "The revoked key no longer works", "GET", "/v1/meta", auth="integrator", tests=[status(401)]
    )
)
integrator["item"][3]["name"] = "A developer cannot export candidates"

admin = {
    "name": "5. Admin monitoring",
    "description": "Needs adminApiKey: one of the API_KEYS values from .env.",
    "item": [
        request(
            "System health",
            "GET",
            "/v1/admin/system",
            auth="admin",
            tests=[
                status(200),
                "const s = pm.response.json();",
                'pm.test("database ok", () => pm.expect(s.database.ok).to.be.true);',
                'pm.test("reports Ollama", () => pm.expect(s.ollama).to.have.keys('
                '"base_url","model","reachable","version","response_ms","model_pulled",'
                '"model_loaded","loaded_models","error"));',
                'pm.test("no uploads left on disk", () => '
                "pm.expect(s.uploads_waiting_for_deletion).to.eql(0));",
            ],
        ),
        request(
            "Latency metrics",
            "GET",
            "/v1/admin/metrics",
            auth="admin",
            tests=[
                status(200),
                "const m = pm.response.json();",
                'pm.test("has per-route latency", () => '
                "pm.expect(m.requests.by_route.length).to.be.above(0));",
                'pm.test("percentiles are ordered", () => m.requests.by_route.forEach(r => '
                "pm.expect(r.p95_ms).to.be.at.least(r.p50_ms)));",
            ],
        ),
        request(
            "List users",
            "GET",
            "/v1/admin/users",
            auth="admin",
            tests=[
                status(200),
                'pm.test("is a list", () => pm.expect(pm.response.json()).to.be.an("array"));',
            ],
        ),
        request(
            "Sign out",
            "POST",
            "/auth/logout",
            tests=[status(204)],
        ),
        request(
            "The old session no longer works",
            "GET",
            "/auth/me",
            tests=[status(401)],
        ),
    ],
}

collection = {
    "info": {
        "name": "CV Insight API",
        "description": (
            "End-to-end checks for the CV Insight API. Run the whole collection in order "
            "(Collection Runner or `npx newman run`). Every JSON answer is validated against "
            "the API's own schemas. Set baseUrl and adminApiKey in the environment."
        ),
        "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
    },
    "item": [health, auth, analyses, integrator, admin],
    "variable": [
        {"key": "password", "value": "postman-pass-1"},
        {"key": "maxPollTries", "value": "300"},
        {"key": "pollDelayMs", "value": "2000"},
        {"key": "schemas", "value": json.dumps(SCHEMAS, separators=(",", ":"))},
    ],
}

environment = {
    "name": "CV Insight local",
    "values": [
        {"key": "baseUrl", "value": "http://localhost:8000", "enabled": True},
        {"key": "adminApiKey", "value": "paste one of API_KEYS from .env", "enabled": True},
    ],
}

if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "cv-insight.postman_collection.json").write_text(
        json.dumps(collection, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (OUT / "local.postman_environment.json").write_text(
        json.dumps(environment, indent=2) + "\n", encoding="utf-8"
    )
    print(f"wrote the collection and environment to {OUT}")
