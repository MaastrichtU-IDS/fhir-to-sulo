"""The ingestion entry point: FHIR JSON text -> :class:`SourceContext`.

This is the whole of Agent 2's runtime surface. It performs no network I/O, so
the "no hidden network calls at run time" criterion is a property of the code
rather than a configuration flag.
"""

from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

from ..contracts import EligibilityOutcome, ResolvedReference, SourceContext
from . import jsonio
from .eligibility import EligibilityEvaluator
from .fhir_rdf import FhirRdfRenderer
from .identity_port import IdentityService, RefusingIdentityService, SubjectContext
from .manifest import Manifest, ManifestError, default_manifest
from .ntriples import serialize
from ..contracts import PILOT_SOURCE_SCOPE_ID
from .profile_conformance import check_declared_profiles, enforceable_profiles
from .references import ReferenceResolver

#: Which resource type each reference-valued in-scope element is expected to
#: name. A mismatch is recorded as evidence, never silently accepted as a
#: person (concept note section 2).
EXPECTED_REFERENCE_TYPES = {
    "Observation.subject": "Patient",
    "Observation.encounter": "Encounter",
    "Observation.performer": "Practitioner",
    "Encounter.subject": "Patient",
    "Encounter.participant.individual": "Practitioner",
}


def _expected_for(path: str) -> Optional[str]:
    # Strip array indices so Encounter.participant[0].individual matches.
    import re
    return EXPECTED_REFERENCE_TYPES.get(re.sub(r"\[\d+\]", "", path))


def ingest_text(json_text: str, manifest: Optional[Manifest] = None,
                identity: Optional[IdentityService] = None,
                dataset_id: str = "synthetic/pilot",
                source_scope_id: str = PILOT_SOURCE_SCOPE_ID,
                fhir_base_url: Optional[str] = None) -> SourceContext:
    m = manifest or default_manifest()
    resource = jsonio.loads(json_text)
    return ingest_resource(resource, json_text=json_text, manifest=m,
                           identity=identity, dataset_id=dataset_id,
                           source_scope_id=source_scope_id,
                           fhir_base_url=fhir_base_url)


def ingest_file(path: str, **kwargs) -> SourceContext:
    with open(path, "r", encoding="utf-8") as fh:
        return ingest_text(fh.read(), **kwargs)


def ingest_resource(resource: Dict[str, Any], json_text: Optional[str] = None,
                    manifest: Optional[Manifest] = None,
                    identity: Optional[IdentityService] = None,
                    dataset_id: str = "synthetic/pilot",
                    source_scope_id: str = PILOT_SOURCE_SCOPE_ID,
                    fhir_base_url: Optional[str] = None) -> SourceContext:
    m = manifest or default_manifest()
    identity = identity or RefusingIdentityService()
    if json_text is None:
        json_text = jsonio.dumps(resource)

    rtype = resource.get("resourceType")
    if rtype not in m.supported_resource_types():
        raise ValueError(
            f"resourceType {rtype!r} is not in the pinned profile set "
            f"{m.supported_resource_types()}"
        )

    version_id = str(resource.get("meta", {}).get("versionId") or "")
    # DR-020. The resource's address at the source it came FROM, not at the
    # pinned manifest's server. Two hospitals both produced
    # https://fhir.example/Observation/1 for their own Observation/1, so the
    # recorded canonical URL was wrong for every source but the pinned one.
    canonical_url = (fhir_base_url or m.server_base) + rtype + "/" + str(resource["id"])
    declared = tuple(str(p) for p in (resource.get("meta", {}).get("profile") or ()))

    # DR-021. The SAME base the canonical URL is built from. These used to
    # disagree whenever fhir_base_url was set: the graph's root IRI came from
    # the pinned manifest while canonical_url came from the source, so the
    # engine was handed a focus node that was not in the graph and every
    # resource failed source validation. The flag was unusable.
    #
    # DR-026. The renderer refuses an element outside the pinned table rather
    # than dropping its content, and that is right -- it is why a resource
    # carrying Observation.focus never silently attached a fetal measurement
    # to the mother. But the refusal used to leave here as ManifestError, and
    # run_file calls this outside any handler, so ONE conformant resource
    # aborted a whole batch: the resources already mapped were discarded, the
    # ones after it were never attempted, and no batch file was written.
    #
    # It is now the same kind of refusal as every other one in this pipeline:
    # REJECTED, with a reason naming the element, carrying the facts its graph
    # key needs so the refusal reaches the batch line and the audit trail.
    # Nothing is dropped silently and no target graph is produced, which is
    # the whole of what the Source fidelity row asks.
    try:
        rendered = FhirRdfRenderer(m).render(resource, base=fhir_base_url)
    except ManifestError as exc:
        return _unrenderable(
            m, resource, json_text, canonical_url, version_id, declared,
            source_scope_id, fhir_base_url, str(exc))

    known = set(m.known_profiles(rtype))
    # R9a. This used to be `manifest_validated | (declared & known)`, so a
    # resource could DECLARE vitalsigns and be reported as validated with
    # nothing checking it. A declared profile now reaches validated_profiles
    # only by passing its constraints; a non-conformant one raises.
    conformant = set(check_declared_profiles(m, resource))
    # DR-023. R9a closed the `declared & known` half of this union and left the
    # other half untouched. `Manifest.validated_profiles` takes the resource
    # TYPE and returns every profile pinned role:"validated" -- for Observation
    # that is vitalsigns -- without ever looking at the resource. So an eGFR
    # that DECLARED vitalsigns was rejected on vs-cat, while the same eGFR that
    # stayed silent was reported as having passed it.
    #
    # A pinned profile now counts as validated on one of two grounds, never on
    # the strength of being pinned:
    #   - it carries enforceable constraints, so it must be declared AND have
    #     passed them (that is `conformant`);
    #   - it carries none, so structural source validation is the whole of what
    #     it asserts and the base profile is genuinely checked.
    enforceable = enforceable_profiles(m, rtype)
    structurally_checked = {
        p for p in m.validated_profiles(rtype) if not enforceable.get(p)}
    validated = tuple(sorted(structurally_checked | conformant))
    unenforceable_declared = tuple(sorted(
        (set(declared) & known) - conformant - structurally_checked))

    resolver = ReferenceResolver(m, effective_base=fhir_base_url)
    raw_refs = resolver.resolve_resource(
        resource,
        expected_types={
            path: t for path, t in (
                (p, _expected_for(p)) for p in _reference_paths(resolver, resource)
            ) if t
        },
    )

    subject_ctx = SubjectContext(
        # DR-024. The base this resource actually came from, not the pinned
        # manifest's. DR-020 fixed canonical_url one line above and left this
        # neighbour reading the pinned value.
        source_server_base=(fhir_base_url or m.server_base), dataset_id=dataset_id,
        source_scope_id=source_scope_id,
        source_resource_iri=canonical_url, source_version_id=version_id,
    )
    refs: Dict[str, ResolvedReference] = dict(identity.establish(raw_refs, subject_ctx))

    verdict = EligibilityEvaluator(m).evaluate(resource, refs)

    unknown_declared = tuple(sorted(set(declared) - known))
    notes = tuple(
        [f"renderer options: {sorted(FhirRdfRenderer(m).options.items())}"]
        + ([f"declared profiles not in the pinned set: {list(unknown_declared)}"]
           if unknown_declared else [])
        # Visible, not silent: the resource claims these and the pilot has no
        # constraints for them, so it is NOT reporting them as validated.
        + ([f"declared profiles recognised but not enforced, so not validated: "
            f"{list(unenforceable_declared)}"]
           if unenforceable_declared else [])
    )

    return SourceContext(
        fhir_release=m.fhir_release,
        canonical_url=canonical_url,
        version_id=version_id,
        declared_profiles=declared,
        validated_profiles=validated,
        source_json_digest=jsonio.digest(json_text),
        rdf_graph=serialize(rendered.triples),
        rdf_content_type=m.data["renderer"]["canonical_media_type"],
        source_status=str(resource.get("status", "")),
        resolved_references=refs,
        terminology_snapshot=m.terminology_snapshot,
        source_scope_id=source_scope_id,
        fhir_base_url=fhir_base_url or m.server_base,
        eligibility=verdict.outcome,
        eligibility_reason=verdict.reason_text,
        unsupported_modifier_extensions=verdict.unsupported_modifier_extensions,
        renderer_id=m.renderer_id,
        notes=notes,
    )


def _reference_paths(resolver: ReferenceResolver, resource: Dict[str, Any]):
    rtype = resource["resourceType"]
    return [path for path, _ in resolver._find_references(resource, rtype, rtype)]


def _unrenderable(m: Manifest, resource: Dict[str, Any], json_text: str,
                  canonical_url: str, version_id: str, declared: Tuple[str, ...],
                  source_scope_id: str, fhir_base_url: Optional[str],
                  detail: str) -> SourceContext:
    """DR-026. A resource the pinned renderer cannot render faithfully.

    It carries every fact the graph key is a function of -- digest, address,
    version, scope, renderer -- because a refusal that cannot be keyed cannot
    be written to a batch line, and a refusal nobody can see is the silent
    drop this pipeline exists to prevent.

    What it deliberately does NOT carry: ``rdf_graph``, ``resolved_references``
    and ``validated_profiles``. Reference resolution and eligibility both walk
    the resource through the same element table that just refused it, so
    running them would either fail again or report on a reading of the
    resource that was never established. Nothing is asserted about a resource
    whose source fidelity could not be shown.

    ``validated_profiles=()`` is load-bearing: a resource that did not render
    has had no profile checked, and DR-023 is the record of what it costs to
    report a profile as validated on any ground other than having checked it.
    """
    return SourceContext(
        fhir_release=m.fhir_release,
        canonical_url=canonical_url,
        version_id=version_id,
        declared_profiles=declared,
        validated_profiles=(),
        source_json_digest=jsonio.digest(json_text),
        rdf_graph="",
        rdf_content_type=m.data["renderer"]["canonical_media_type"],
        source_status=str(resource.get("status", "")),
        resolved_references={},
        terminology_snapshot=m.terminology_snapshot,
        source_scope_id=source_scope_id,
        fhir_base_url=fhir_base_url or m.server_base,
        eligibility=EligibilityOutcome.REJECTED,
        eligibility_reason="unrenderable-source: %s" % detail,
        renderer_id=m.renderer_id,
        notes=("the pinned renderer refused this resource, so no target graph "
               "was produced and no profile was checked: %s" % detail,),
    )
