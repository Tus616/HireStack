import re
from datetime import datetime, timezone
from typing import Dict, Iterable, List, Optional

from backend.models import (
    ArchitectureDiagram,
    ArchitectureDiagramSet,
    ArchitectureEdge,
    ArchitectureEvidence,
    ArchitectureNode,
    CandidateProjectAnalysis,
)

DIAGRAM_VERSION = "architecture-diagram-v1"
DIAGRAM_TYPES = [
    "OVERALL_SYSTEM",
    "FRONTEND_BACKEND_DATABASE",
    "API_REQUEST_FLOW",
    "AUTHENTICATION_FLOW",
    "FEATURE_FLOW",
    "EXTERNAL_INTEGRATIONS",
    "DATA_MODEL_RELATIONSHIPS",
]

SECRET_PATH_PARTS = {".env", "secret", "secrets", "credential", "credentials", "token", "private_key"}


def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-") or "item"


def _safe_path(path: Optional[str]) -> Optional[str]:
    if not path:
        return None
    normalized = path.replace("\\", "/").lstrip("/")
    if ".." in normalized.split("/"):
        return None
    lowered = normalized.lower()
    if any(part in lowered for part in SECRET_PATH_PARTS):
        return None
    if re.match(r"^[a-zA-Z]:/", normalized):
        return None
    return normalized


def _unique_paths(paths: Iterable[Optional[str]]) -> List[str]:
    result: List[str] = []
    for path in paths:
        safe = _safe_path(path)
        if safe and safe not in result:
            result.append(safe)
    return result[:8]


def _evidence(source_type: str, label: str, paths: Iterable[Optional[str]], confidence: str = "MEDIUM") -> List[ArchitectureEvidence]:
    safe_paths = _unique_paths(paths)
    if safe_paths:
        return [
            ArchitectureEvidence(source_type=source_type, relative_path=path, label=label, confidence=confidence)
            for path in safe_paths
        ]
    return [ArchitectureEvidence(source_type=source_type, label=label, confidence=confidence)]


class ArchitectureDiagramService:
    def __init__(self, enhancer=None):
        self.enhancer = enhancer

    async def generate(self, analysis: CandidateProjectAnalysis) -> ArchitectureDiagramSet:
        diagrams = [self._diagram_for(diagram_type, analysis) for diagram_type in DIAGRAM_TYPES]
        diagram_set = ArchitectureDiagramSet(
            project_id=analysis.project_id,
            owner_session_id=analysis.owner_session_id,
            owner_uid=analysis.owner_uid,
            source_analysis_id=analysis.id or "",
            version=DIAGRAM_VERSION,
            generated_at=datetime.now(timezone.utc),
            diagrams=diagrams,
            warnings=self._set_warnings(diagrams),
        )
        if self.enhancer:
            try:
                enhanced = await self.enhancer(diagram_set)
                if enhanced and self._same_graph_shape(diagram_set, enhanced):
                    return enhanced
            except Exception:
                pass
        return diagram_set

    @staticmethod
    def _same_graph_shape(original: ArchitectureDiagramSet, enhanced: ArchitectureDiagramSet) -> bool:
        original_pairs = [(node.id, diagram.diagram_type) for diagram in original.diagrams for node in diagram.nodes]
        enhanced_pairs = [(node.id, diagram.diagram_type) for diagram in enhanced.diagrams for node in diagram.nodes]
        return original_pairs == enhanced_pairs

    @staticmethod
    def _set_warnings(diagrams: List[ArchitectureDiagram]) -> List[str]:
        missing = [diagram.title for diagram in diagrams if not diagram.nodes]
        if not missing:
            return []
        return [f"Limited evidence for: {', '.join(missing)}"]

    def _diagram_for(self, diagram_type: str, analysis: CandidateProjectAnalysis) -> ArchitectureDiagram:
        builders = {
            "OVERALL_SYSTEM": self._overall_system,
            "FRONTEND_BACKEND_DATABASE": self._frontend_backend_database,
            "API_REQUEST_FLOW": self._api_request_flow,
            "AUTHENTICATION_FLOW": self._authentication_flow,
            "FEATURE_FLOW": self._feature_flow,
            "EXTERNAL_INTEGRATIONS": self._external_integrations,
            "DATA_MODEL_RELATIONSHIPS": self._data_model_relationships,
        }
        return builders[diagram_type](analysis)

    def _component_nodes(self, analysis: CandidateProjectAnalysis) -> List[ArchitectureNode]:
        nodes: List[ArchitectureNode] = []
        for component in analysis.architecture_components:
            paths = [*component.evidence_paths]
            nodes.append(ArchitectureNode(
                id=f"component-{_slug(component.id or component.name)}",
                label=component.name,
                node_type=component.category or "Component",
                description=component.description,
                related_paths=_unique_paths(paths),
                confidence="MEDIUM",
                evidence=_evidence("architecture_component", component.name, paths),
            ))
        return nodes

    def _overall_system(self, analysis: CandidateProjectAnalysis) -> ArchitectureDiagram:
        nodes = self._component_nodes(analysis)
        edges: List[ArchitectureEdge] = []
        id_by_label = {node.label.lower(): node.id for node in nodes}
        for component in analysis.architecture_components:
            source = id_by_label.get(component.name.lower())
            if not source:
                continue
            for target_label in component.connects_to:
                target = id_by_label.get(target_label.lower())
                if target:
                    edges.append(ArchitectureEdge(
                        id=f"edge-{source}-{target}",
                        source=source,
                        target=target,
                        label="connects to",
                        evidence=_evidence("architecture_component", component.name, component.evidence_paths),
                    ))
        return ArchitectureDiagram(
            diagram_type="OVERALL_SYSTEM",
            title="Overall System Architecture",
            description="Detected architecture components and their grounded relationships.",
            nodes=nodes,
            edges=edges,
            warnings=[] if nodes else ["No architecture components were detected."],
        )

    def _frontend_backend_database(self, analysis: CandidateProjectAnalysis) -> ArchitectureDiagram:
        tech_nodes: Dict[str, ArchitectureNode] = {}
        for tech in analysis.technologies:
            category = tech.category.lower()
            if any(item in category for item in ["frontend", "backend", "database"]):
                node_id = f"tech-{_slug(tech.category)}-{_slug(tech.name)}"
                tech_nodes[node_id] = ArchitectureNode(
                    id=node_id,
                    label=tech.name,
                    node_type=tech.category,
                    description=tech.reason,
                    related_paths=_unique_paths(tech.evidence_paths),
                    confidence=tech.confidence,
                    evidence=_evidence("technology", tech.name, tech.evidence_paths, tech.confidence),
                )
        for db in analysis.database_technologies:
            node_id = f"database-{_slug(db)}"
            tech_nodes.setdefault(node_id, ArchitectureNode(
                id=node_id,
                label=db,
                node_type="Database",
                description=f"Database technology detected in project analysis: {db}.",
                confidence="MEDIUM",
                evidence=_evidence("database", db, []),
            ))
        nodes = list(tech_nodes.values())
        frontend = [node for node in nodes if "frontend" in node.node_type.lower()]
        backend = [node for node in nodes if "backend" in node.node_type.lower()]
        database = [node for node in nodes if "database" in node.node_type.lower()]
        edges = []
        for source in frontend:
            for target in backend:
                edges.append(ArchitectureEdge(id=f"edge-{source.id}-{target.id}", source=source.id, target=target.id, label="calls"))
        for source in backend:
            for target in database:
                edges.append(ArchitectureEdge(id=f"edge-{source.id}-{target.id}", source=source.id, target=target.id, label="persists"))
        return ArchitectureDiagram(
            diagram_type="FRONTEND_BACKEND_DATABASE",
            title="Frontend -> Backend -> Database Flow",
            description="Detected frontend, backend, and database technologies.",
            nodes=nodes,
            edges=edges,
            warnings=[] if nodes else ["No frontend/backend/database evidence was detected."],
        )

    def _api_request_flow(self, analysis: CandidateProjectAnalysis) -> ArchitectureDiagram:
        nodes = []
        edges = []
        client = ArchitectureNode(id="request-client", label="Client Request", node_type="Client", description="A caller reaching detected API endpoints.", confidence="LOW")
        if analysis.api_endpoints:
            nodes.append(client)
        for endpoint in analysis.api_endpoints[:30]:
            node = ArchitectureNode(
                id=f"api-{_slug(endpoint.method)}-{_slug(endpoint.route)}",
                label=f"{endpoint.method} {endpoint.route}",
                node_type="API Endpoint",
                description=endpoint.handler or "Detected API route.",
                related_paths=_unique_paths([endpoint.source_file]),
                confidence=endpoint.confidence,
                evidence=_evidence("api_endpoint", endpoint.route, [endpoint.source_file], endpoint.confidence),
            )
            nodes.append(node)
            edges.append(ArchitectureEdge(id=f"edge-request-{node.id}", source=client.id, target=node.id, label="requests"))
        return ArchitectureDiagram(
            diagram_type="API_REQUEST_FLOW",
            title="API Request Flow",
            description="Detected API routes from analysis evidence.",
            nodes=nodes,
            edges=edges,
            warnings=[] if analysis.api_endpoints else ["No API endpoints were detected."],
        )

    def _authentication_flow(self, analysis: CandidateProjectAnalysis) -> ArchitectureDiagram:
        candidates = []
        for item in [*analysis.important_files, *[entry.model_dump() for entry in analysis.entry_points]]:
            text = " ".join(str(value) for value in item.values()).lower()
            if any(term in text for term in ["auth", "login", "firebase", "jwt", "session"]):
                path = item.get("relative_path") or item.get("source_file")
                candidates.append((item, path))
        nodes = [
            ArchitectureNode(
                id=f"auth-{_slug(path or item.get('category', 'auth'))}",
                label=(path or item.get("category") or "Authentication Evidence"),
                node_type="Authentication",
                description=item.get("reason") or item.get("explanation") or "Authentication-related project evidence.",
                related_paths=_unique_paths([path]),
                confidence="MEDIUM",
                evidence=_evidence("authentication", "Authentication evidence", [path]),
            )
            for item, path in candidates[:12]
        ]
        edges = [
            ArchitectureEdge(id=f"edge-{nodes[index].id}-{nodes[index + 1].id}", source=nodes[index].id, target=nodes[index + 1].id, label="related")
            for index in range(len(nodes) - 1)
        ]
        return ArchitectureDiagram(
            diagram_type="AUTHENTICATION_FLOW",
            title="Authentication Flow",
            description="Authentication-related files and entry points detected in analysis.",
            nodes=nodes,
            edges=edges,
            warnings=[] if nodes else ["No authentication-specific evidence was detected."],
        )

    def _feature_flow(self, analysis: CandidateProjectAnalysis) -> ArchitectureDiagram:
        nodes = []
        edges = []
        for flow in analysis.feature_flows[:10]:
            flow_node = ArchitectureNode(
                id=f"feature-{_slug(flow.name)}",
                label=flow.name,
                node_type="Feature Flow",
                description="Detected feature flow from project analysis.",
                confidence=flow.confidence,
                evidence=_evidence("feature_flow", flow.name, [], flow.confidence),
            )
            nodes.append(flow_node)
            previous = flow_node
            for index, step in enumerate(flow.steps[:8]):
                step_node = ArchitectureNode(
                    id=f"{flow_node.id}-step-{index + 1}",
                    label=step[:80],
                    node_type="Flow Step",
                    description=step,
                    confidence=flow.confidence,
                    evidence=_evidence("feature_flow_step", flow.name, [], flow.confidence),
                )
                nodes.append(step_node)
                edges.append(ArchitectureEdge(id=f"edge-{previous.id}-{step_node.id}", source=previous.id, target=step_node.id, label="then"))
                previous = step_node
        return ArchitectureDiagram(
            diagram_type="FEATURE_FLOW",
            title="Feature-Specific Flow",
            description="Detected feature flows and their ordered steps.",
            nodes=nodes,
            edges=edges,
            warnings=[] if nodes else ["No feature flows were detected."],
        )

    def _external_integrations(self, analysis: CandidateProjectAnalysis) -> ArchitectureDiagram:
        nodes = [
            ArchitectureNode(
                id=f"external-{_slug(service)}",
                label=service,
                node_type="External Service",
                description=f"External integration detected in project analysis: {service}.",
                confidence="MEDIUM",
                evidence=_evidence("external_service", service, []),
            )
            for service in analysis.external_services
        ]
        return ArchitectureDiagram(
            diagram_type="EXTERNAL_INTEGRATIONS",
            title="External Integrations",
            description="External services detected from project evidence.",
            nodes=nodes,
            edges=[],
            warnings=[] if nodes else ["No external integrations were detected."],
        )

    def _data_model_relationships(self, analysis: CandidateProjectAnalysis) -> ArchitectureDiagram:
        paths = []
        for file in analysis.important_files:
            text = " ".join(str(value) for value in file.values()).lower()
            if any(term in text for term in ["model", "schema", "database", "collection", "entity"]):
                paths.append(file.get("relative_path"))
        nodes = [
            ArchitectureNode(
                id=f"model-{_slug(path)}",
                label=path.split("/")[-1],
                node_type="Data Model",
                description="Data model or schema-related file detected in analysis.",
                related_paths=_unique_paths([path]),
                confidence="MEDIUM",
                evidence=_evidence("data_model", path, [path]),
            )
            for path in _unique_paths(paths)
        ]
        edges = [
            ArchitectureEdge(id=f"edge-{nodes[index].id}-{nodes[index + 1].id}", source=nodes[index].id, target=nodes[index + 1].id, label="related")
            for index in range(len(nodes) - 1)
        ]
        return ArchitectureDiagram(
            diagram_type="DATA_MODEL_RELATIONSHIPS",
            title="Data Model Relationships",
            description="Data model and schema files detected from project evidence.",
            nodes=nodes,
            edges=edges,
            warnings=[] if nodes else ["No data model relationship evidence was detected."],
        )
