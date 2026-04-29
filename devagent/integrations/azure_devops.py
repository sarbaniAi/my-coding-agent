"""Azure DevOps integration — pipelines, work items, repos.

Supports:
- Trigger and monitor CI/CD pipelines
- Create and manage work items (tasks, bugs, user stories)
- Browse repositories and PRs
- Check build and release status

Authentication: Personal Access Token (PAT) or Azure Entra ID.
"""

from __future__ import annotations

import base64
import json
from typing import Any

import aiohttp

from devagent.tools.base import Tool, ToolResult


class AzureDevOpsTool(Tool):
    name = "AzureDevOps"
    description = (
        "Interact with Azure DevOps: trigger pipelines, check build status, "
        "create work items, and manage repos. "
        "Requires Azure DevOps organization URL and authentication."
    )
    parameters = {
        "type": "object",
        "properties": {
            "operation": {
                "type": "string",
                "enum": [
                    "pipeline_run", "pipeline_status", "pipeline_list",
                    "workitem_create", "workitem_get", "workitem_update", "workitem_query",
                    "repo_list", "pr_create", "pr_list",
                    "build_log",
                ],
                "description": "Azure DevOps operation to perform.",
            },
            "project": {
                "type": "string",
                "description": "Azure DevOps project name.",
            },
            "params": {
                "type": "object",
                "description": "Operation-specific parameters.",
            },
        },
        "required": ["operation", "project"],
    }
    is_read_only = False
    is_local_only = False
    requires_confirmation = True

    def __init__(self, org_url: str = "", pat: str = ""):
        self._org_url = org_url.rstrip("/")
        self._headers = {
            "Content-Type": "application/json",
            "Authorization": f"Basic {base64.b64encode(f':{pat}'.encode()).decode()}",
        }

    async def execute(
        self,
        operation: str,
        project: str,
        params: dict[str, Any] | None = None,
    ) -> ToolResult:
        params = params or {}

        handlers = {
            "pipeline_run": self._pipeline_run,
            "pipeline_status": self._pipeline_status,
            "pipeline_list": self._pipeline_list,
            "workitem_create": self._workitem_create,
            "workitem_get": self._workitem_get,
            "workitem_update": self._workitem_update,
            "workitem_query": self._workitem_query,
            "repo_list": self._repo_list,
            "pr_create": self._pr_create,
            "pr_list": self._pr_list,
            "build_log": self._build_log,
        }

        handler = handlers.get(operation)
        if not handler:
            return ToolResult.failure(f"Unknown Azure DevOps operation: {operation}")

        try:
            return await handler(project, params)
        except aiohttp.ClientError as e:
            return ToolResult.failure(f"Azure DevOps API error: {e}")
        except Exception as e:
            return ToolResult.failure(f"Error: {e}")

    async def _api_call(
        self, method: str, url: str, data: dict | None = None
    ) -> dict:
        """Make an authenticated Azure DevOps REST API call."""
        async with aiohttp.ClientSession() as session:
            kwargs: dict[str, Any] = {"headers": self._headers}
            if data:
                kwargs["json"] = data

            async with session.request(method, url, **kwargs) as resp:
                if resp.status >= 400:
                    text = await resp.text()
                    raise RuntimeError(f"API {resp.status}: {text[:500]}")
                return await resp.json()

    async def _pipeline_run(self, project: str, params: dict) -> ToolResult:
        pipeline_id = params.get("pipeline_id")
        branch = params.get("branch", "main")
        url = f"{self._org_url}/{project}/_apis/pipelines/{pipeline_id}/runs?api-version=7.1"
        body = {
            "resources": {
                "repositories": {"self": {"refName": f"refs/heads/{branch}"}}
            }
        }
        result = await self._api_call("POST", url, body)
        run_id = result.get("id")
        return ToolResult.success(
            f"Pipeline {pipeline_id} triggered. Run ID: {run_id}\n"
            f"URL: {result.get('_links', {}).get('web', {}).get('href', 'N/A')}"
        )

    async def _pipeline_status(self, project: str, params: dict) -> ToolResult:
        run_id = params.get("run_id")
        url = f"{self._org_url}/{project}/_apis/pipelines/runs/{run_id}?api-version=7.1"
        result = await self._api_call("GET", url)
        state = result.get("state", "unknown")
        result_status = result.get("result", "in progress")
        return ToolResult.success(f"Run {run_id}: state={state}, result={result_status}")

    async def _pipeline_list(self, project: str, params: dict) -> ToolResult:
        url = f"{self._org_url}/{project}/_apis/pipelines?api-version=7.1"
        result = await self._api_call("GET", url)
        pipelines = result.get("value", [])
        lines = [f"  {p['id']}: {p['name']}" for p in pipelines[:20]]
        return ToolResult.success(f"Pipelines ({len(pipelines)}):\n" + "\n".join(lines))

    async def _workitem_create(self, project: str, params: dict) -> ToolResult:
        wi_type = params.get("type", "Task")
        title = params.get("title", "")
        description = params.get("description", "")
        url = f"{self._org_url}/{project}/_apis/wit/workitems/${wi_type}?api-version=7.1"
        body = [
            {"op": "add", "path": "/fields/System.Title", "value": title},
            {"op": "add", "path": "/fields/System.Description", "value": description},
        ]
        headers = {**self._headers, "Content-Type": "application/json-patch+json"}
        async with aiohttp.ClientSession() as session:
            async with session.patch(url, headers=headers, json=body) as resp:
                result = await resp.json()
        wi_id = result.get("id")
        return ToolResult.success(f"Created {wi_type} #{wi_id}: {title}")

    async def _workitem_get(self, project: str, params: dict) -> ToolResult:
        wi_id = params.get("id")
        url = f"{self._org_url}/{project}/_apis/wit/workitems/{wi_id}?api-version=7.1"
        result = await self._api_call("GET", url)
        fields = result.get("fields", {})
        return ToolResult.success(json.dumps(fields, indent=2, default=str))

    async def _workitem_update(self, project: str, params: dict) -> ToolResult:
        wi_id = params.get("id")
        updates = params.get("updates", [])
        url = f"{self._org_url}/{project}/_apis/wit/workitems/{wi_id}?api-version=7.1"
        body = [{"op": "replace", "path": f"/fields/{u['field']}", "value": u["value"]} for u in updates]
        headers = {**self._headers, "Content-Type": "application/json-patch+json"}
        async with aiohttp.ClientSession() as session:
            async with session.patch(url, headers=headers, json=body) as resp:
                await resp.json()
        return ToolResult.success(f"Updated work item #{wi_id}")

    async def _workitem_query(self, project: str, params: dict) -> ToolResult:
        wiql = params.get("query", "SELECT [System.Id], [System.Title] FROM WorkItems WHERE [System.State] = 'Active'")
        url = f"{self._org_url}/{project}/_apis/wit/wiql?api-version=7.1"
        result = await self._api_call("POST", url, {"query": wiql})
        items = result.get("workItems", [])
        return ToolResult.success(f"Found {len(items)} work items: {json.dumps(items[:10])}")

    async def _repo_list(self, project: str, params: dict) -> ToolResult:
        url = f"{self._org_url}/{project}/_apis/git/repositories?api-version=7.1"
        result = await self._api_call("GET", url)
        repos = result.get("value", [])
        lines = [f"  {r['name']}: {r.get('webUrl', 'N/A')}" for r in repos]
        return ToolResult.success(f"Repositories ({len(repos)}):\n" + "\n".join(lines))

    async def _pr_create(self, project: str, params: dict) -> ToolResult:
        repo = params.get("repo", "")
        url = f"{self._org_url}/{project}/_apis/git/repositories/{repo}/pullrequests?api-version=7.1"
        body = {
            "sourceRefName": f"refs/heads/{params.get('source_branch', '')}",
            "targetRefName": f"refs/heads/{params.get('target_branch', 'main')}",
            "title": params.get("title", ""),
            "description": params.get("description", ""),
        }
        result = await self._api_call("POST", url, body)
        pr_id = result.get("pullRequestId")
        return ToolResult.success(f"Created PR #{pr_id}: {params.get('title', '')}")

    async def _pr_list(self, project: str, params: dict) -> ToolResult:
        repo = params.get("repo", "")
        url = f"{self._org_url}/{project}/_apis/git/repositories/{repo}/pullrequests?api-version=7.1"
        result = await self._api_call("GET", url)
        prs = result.get("value", [])
        lines = [f"  #{p['pullRequestId']}: {p['title']} ({p['status']})" for p in prs[:20]]
        return ToolResult.success(f"Pull Requests ({len(prs)}):\n" + "\n".join(lines))

    async def _build_log(self, project: str, params: dict) -> ToolResult:
        build_id = params.get("build_id")
        url = f"{self._org_url}/{project}/_apis/build/builds/{build_id}/logs?api-version=7.1"
        result = await self._api_call("GET", url)
        logs = result.get("value", [])
        return ToolResult.success(f"Build {build_id} has {len(logs)} log entries")
