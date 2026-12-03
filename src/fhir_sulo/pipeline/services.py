"""Host-side service calls the maps need: policy, ingest, identity, terminology.

Moved here from the test harness. Concept note section 3 gives the host map
selection, identity, terminology, batching and versioning; this is that work,
in production code, so the composed path does not have to import from
``tests/``.

Nothing here constructs a target triple. Each function answers one question a
map's run-binding manifest declares it needs answered -- who is this reference,
what is this quality's IRI, what is this unit's IRI -- and the answers travel
into the engine as ``staticVars``.
"""

from __future__ import annotations

import copy
import re
from pathlib import Path
from typing import Optional


def policy_bundle(quality_mode: Optional[str] = "per-observation"):
    """The pinned policy tables, with the quality-identity mode set explicitly.

    The shipped default is ``None`` and rejects every request (review item R2).
    A test that wants a materialized graph must therefore name a mode, which is
    the point: no run can silently pick one.
    """
    from fhir_sulo.policy import PolicyBundle

    bundle = PolicyBundle.load()
    identity = copy.deepcopy(dict(bundle.identity))
    identity["quality_identity"]["mode"] = quality_mode
    return PolicyBundle(
        identity=identity,
        code_interpretation=bundle.code_interpretation,
        participation_type=bundle.participation_type,
        unit=bundle.unit,
        source_dir=bundle.source_dir,
    )


# These WERE the scope every resource was keyed under, hardcoded, so two
# healthcare systems that each held Patient/123 produced ONE person -- a
# silent false merge, and the exact failure identity-policy.v1.json promises
# it prevents ("two sources that both hold Patient/p123 get different IRIs").
# The scope now travels on the SourceContext, because in a multi-source run it
# varies per resource. Re-exported only so existing callers keep resolving.
from fhir_sulo.contracts import PILOT_FHIR_BASE_URL as FHIR_BASE
from fhir_sulo.contracts import PILOT_SOURCE_SCOPE_ID as SCOPE_ID


class ReferenceNotAPerson(RuntimeError):
    """The host declined to claim an entity for this FHIR reference.

    Concept note section 2 and the frozen ``ResolvedReference`` contract: a
    resolved FHIR reference carries no person-equivalence claim, and an
    ambiguous one must never silently merge.  Raised instead of inventing
    candidate evidence for the identity service to reject.
    """

    def __init__(self, reason_code: str, reason: str) -> None:
        super().__init__("%s: %s" % (reason_code, reason))
        self.reason_code = reason_code
        self.reason = reason


def source_context(json_path: Path, source_scope_id: Optional[str] = None,
                   fhir_base_url: Optional[str] = None):
    """Agent 2's ``SourceContext``: rendered RDF, resolved references, eligibility.

    ``source_scope_id`` is which source the resource came from. Leaving it
    None takes the ingest default, which is correct only for a single-source
    run -- see DR-014 for what happens when several sources share one scope.
    """
    from fhir_sulo.ingest import ingest_file

    kwargs = {}
    if source_scope_id is not None:
        kwargs["source_scope_id"] = source_scope_id
    if fhir_base_url is not None:
        kwargs["fhir_base_url"] = fhir_base_url
    return ingest_file(str(json_path), **kwargs)


def _scope_of(ctx) -> "SourceScope":
    """Where this resource came from, per resource, never a module constant.

    An entity IRI is keyed on the scope, so getting this wrong does not fail
    loudly -- it fuses two different people who happen to share a resource id
    at two different healthcare systems.
    """
    scope_id = getattr(ctx, "source_scope_id", None)
    base = getattr(ctx, "fhir_base_url", None)
    if not scope_id or not base:
        raise ReferenceNotAPerson(
            "source-scope-unknown",
            "this SourceContext carries no source scope, so there is nothing to key an "
            "entity in. A resource whose origin is unknown cannot be keyed: doing it "
            "under a default would merge it with every other source's resource of the "
            "same id.",
        )
    from fhir_sulo.identity import SourceScope

    return SourceScope(scope_id, base)

_ELEMENT_INDEX = re.compile(r"\[\d+\]")


def _target_rule(svc, element_path: str):
    """The reviewed entry for this element, or a refusal.

    DR-022. Two questions, deliberately separate. ``fhir_r4_targets`` is a
    fact about the FHIR R4 specification -- a target outside it is
    non-conformant input (ID-R5). ``person_denoting`` is an ontological
    interpretation and carries a review status, because
    ``Observation.subject`` -> ``Group`` is perfectly conformant FHIR with no
    human in it.

    R13a. A third list, ``person_behind_an_undereferenced_role``, splits the
    second question in two. ``Group``, ``Device`` and ``Location`` are not
    person-denoting because no human is there. ``PractitionerRole`` is not
    person-denoting because the human is one dereference away and this pilot
    does not take it. Both refuse; only the first is a fact about the data.
    """
    table = (svc.policy.identity.get("reference_target_interpretation") or {})
    key = _ELEMENT_INDEX.sub("", element_path)
    rule = (table.get("elements") or {}).get(key)
    if rule is None:
        raise ReferenceNotAPerson(
            "element-not-in-reference-target-table",
            "element %r has no entry in identity-policy reference_target_interpretation, "
            "so there is no reviewed statement of which target types it may point at or "
            "which of them denote a person. Defaulting to the expected type is what let "
            "Observation.subject -> Device/123 mint Patient/123 (DR-022)." % key,
        )
    return (
        key,
        tuple(rule.get("fhir_r4_targets") or ()),
        tuple(rule.get("person_denoting") or ()),
        tuple(rule.get("person_behind_an_undereferenced_role") or ()),
    )


def _person_target_type(svc, element_path: str, actual: str, expected_type: str, raw: str):
    """Check the type the reference ACTUALLY points at. Never substitute."""
    key, legal, person, behind_a_role = _target_rule(svc, element_path)
    if expected_type not in person:
        # The caller and the reviewed table disagree about what this element is
        # for. That is a defect in one of them, not something to paper over.
        from fhir_sulo.identity.service import PolicyInconsistent

        raise PolicyInconsistent(
            "caller asked %r of %s but the reviewed table's person_denoting types for it "
            "are %s" % (expected_type, key, ", ".join(person) or "(none)"))
    if not actual:
        raise ReferenceNotAPerson(
            "reference-target-type-unparsed",
            "reference %r gave reference resolution no target resource type, so which "
            "person it names cannot be established." % raw,
        )
    if actual not in legal:
        raise ReferenceNotAPerson(
            "unexpected-resource-type",
            "ID-R5. %s points at a %s (%r), which is not a legal target for that element "
            "in FHIR R4 (%s). This is non-conformant input, not an identity question."
            % (key, actual, raw, " | ".join(legal)),
        )
    if actual in behind_a_role:
        # R13a, answered 2026-12-02. Identical outcome to ID-R15, different
        # truth claim. ID-R15 says "there is no person to mint", which against
        # a PractitionerRole is not something this pipeline knows.
        #
        # The first version of this message overcorrected and asserted the
        # opposite -- that a human IS reachable via .practitioner. R4 makes
        # PractitionerRole.practitioner OPTIONAL (0..1), so a conformant
        # PractitionerRole may name nobody, and we do not dereference it, so
        # we cannot tell. Replacing one unconditional claim with its negation
        # is not a fix; found by adversarial review, 2026-12-02.
        #
        # What is true, and all that is true: we decline to look. The message
        # says that and no more, which is still enough to do ID-R16's job of
        # separating OUR limit from a defect in the operator's data.
        raise ReferenceNotAPerson(
            "person-behind-an-undereferenced-role",
            "ID-R16. %s points at a %s (%r). That is conformant FHIR. A %s may name "
            "a human through its optional .practitioner reference (0..1 in R4); this "
            "pipeline does not dereference that hop, so it neither confirms nor "
            "denies that one is there, and no person is minted. This is a limit of "
            "this pipeline, not a defect in the source. Minting a person FROM the "
            "role resource instead would key a human on a role's identity, which is "
            "the OntoClean error R8a corrected (DR-010)."
            % (key, actual, raw, actual),
        )
    if actual not in person:
        raise ReferenceNotAPerson(
            "target-is-not-a-person",
            # "names no SINGLE person" rather than "names no human": a Group
            # may enumerate real humans via member.entity. None of them is the
            # subject -- the Group is -- so there is no person to mint even
            # with unlimited dereferencing, which is why this is ID-R15 and
            # not ID-R16. The old wording claimed something stronger and, for
            # a Group of patients, false.
            "ID-R15. %s points at a %s (%r). That is conformant FHIR -- R4 allows %s "
            "here -- but only %s denote a single person here, so there is no person to "
            "mint. A %s names no one individual this record is about, and keying it as "
            "one would have given it this source's %s of the same id."
            % (key, actual, raw, " | ".join(legal), " | ".join(person), actual, person[0]),
        )
    return actual, person


def entity_for_reference(svc, ctx, element_path: str, expected_type: str):
    """Agent 5's ``EntityIdentity`` for one of Agent 2's resolved references.

    The candidate evidence comes from Agent 2's reference resolver; nothing is
    fabricated.  An ambiguous or unresolvable reference therefore yields no
    entity, which is why ``egfr-reference-ambiguous`` and
    ``egfr-reference-unresolvable`` cannot produce a target graph even though
    their source shape is otherwise conformant.
    """
    from fhir_sulo.identity import IdentityRequest, ReferenceEvidence, SourceScope

    # DR-025. An element the resolver never saw used to escape as a bare
    # KeyError. Encounter.participant is 0..1 in R4 and a participant may
    # carry a `type` with no `individual`, which ingests as ELIGIBLE -- so an
    # operator met a traceback rather than a reason. Declining is a designed
    # outcome of this function; crashing is not.
    try:
        ref = ctx.resolved_references[element_path]
    except KeyError:
        raise ReferenceNotAPerson(
            "reference-element-absent",
            "%s is not present in this resource, so there is no reference to key a "
            "person from. Reference resolution saw: %s"
            % (element_path, ", ".join(sorted(ctx.resolved_references)) or "(none)"),
        )
    ev = ref.evidence

    if ref.ambiguous or ev.kind == "ambiguous":
        raise ReferenceNotAPerson(
            "ambiguous-reference",
            "%s resolved ambiguously (%s); no reviewed merge rule exists, so no "
            "entity is claimed" % (ev.raw_reference, "; ".join(ev.notes)),
        )

    if ev.kind == "identifier-only" and ev.identifier_system and ev.identifier_value:
        # R8b. A logical reference has no address, so there is nothing to key on
        # UNLESS the identifier system is person-identifying. That is a policy
        # question, so this states the facts and lets the service answer it:
        # ID-R12 keys on the identifier, ID-R14 rejects if it is not allowlisted.
        # DR-025. This branch used to substitute expected_type and ignore
        # Reference.type, so the DR-022 defect survived here in full: a
        # subject written {"type": "Device", "identifier": {...}} was accepted
        # and returned the person that identifier names, while the same claim
        # written "Device/123" was refused. The two spellings are the same
        # assertion and must get the same answer.
        #
        # Reference.type is the only statement a logical reference makes about
        # what it points at. If it is absent there is nothing to check, and
        # defaulting to the expected type is exactly how this went wrong
        # twice, so it is refused instead.
        logical_type, person_types = _person_target_type(
            svc, element_path, ev.target_resource_type, expected_type, ev.raw_reference)
        evidence = ReferenceEvidence(
            evidence_id=element_path,
            kind=ev.kind,
            source_scope=_scope_of(ctx),
            resource_type=logical_type,
            resource_id="",
            identifier_system=ev.identifier_system,
            identifier_value=ev.identifier_value,
        )
        outcome = svc.resolve(
            IdentityRequest(ev.raw_reference, person_types, (evidence,),
                            entity_kind="person",
                            referring_resource_url=ctx.canonical_url)
        )
        if not outcome.is_resolved:
            raise ReferenceNotAPerson(outcome.reason_code, outcome.reason)
        return outcome.unwrap()

    if ev.resolved_target is None or ev.kind in ("unresolvable", "identifier-only"):
        # Zero candidates: the identity service's own ID-R2 rejection.
        _key, _legal, person_types, _behind_a_role = _target_rule(svc, element_path)
        outcome = svc.resolve(IdentityRequest(ev.raw_reference, person_types, ()))
        raise ReferenceNotAPerson(outcome.reason_code, outcome.reason)

    # IR-604: contained-reference scoping used to be applied here, by building
    # "<scope>|contained|<container url>" into SourceScope.scope_id and
    # stripping the '#' by hand. The identity service owns that rule now --
    # it is declared in policies/identity-policy.v1.json under
    # contained_reference_scoping -- so this caller states the facts and lets
    # the service derive the scope. The resulting IRIs are unchanged.
    if ev.kind == "contained":
        resource_id = ev.resolved_target
        canonical = None
        container_url = ctx.canonical_url
    else:
        # DR-018. The parsed target, not the last path segment.
        # rsplit("/", 1)[-1] turned Patient/123/_history/2 into the id "2",
        # so a versioned reference to patient 123 was attributed to patient 2
        # -- silently, status `mapped`.
        if ev.target_server_base:
            # A reference into ANOTHER server. Keying it in the ingesting
            # source's scope would assert that their Patient/987 and ours are
            # one person, which is exactly the unrecorded cross-source merge
            # reference_scope.cross_source_merge refuses. Parallel to ID-R9
            # for a contained reference with no container.
            raise ReferenceNotAPerson(
                "cross-server-reference-unscoped",
                "reference %r names server %r, not the ingesting source's %r. There is no "
                "scope id for that server, and keying it in this one would merge their "
                "patient with ours. Supply the other server as its own source, or record "
                "cross-source evidence."
                % (ev.raw_reference, ev.target_server_base, ctx.fhir_base_url),
            )
        resource_id = ev.target_resource_id
        if not resource_id:
            raise ReferenceNotAPerson(
                "reference-target-unparsed",
                "reference %r resolved to %r but reference resolution did not parse a "
                "target resource id from it, so there is nothing to key on."
                % (ev.raw_reference, ev.resolved_target),
            )
        canonical = ev.resolved_target
        container_url = None

    # DR-022. The type the reference POINTS AT, checked against the reviewed
    # table -- never the type the element was expected to point at. Passing
    # expected_type here made both sides of ID-R5's check the same value, so a
    # Device subject minted the Patient of the same id and inherited their
    # national person number, with key_inputs recording "Patient".
    actual_type, person_types = _person_target_type(
        svc, element_path, ev.target_resource_type, expected_type, ev.raw_reference)
    evidence = ReferenceEvidence(
        evidence_id=element_path,
        kind=ev.kind,
        source_scope=_scope_of(ctx),
        resource_type=actual_type,
        resource_id=resource_id,
        canonical_url=canonical,
        container_url=container_url,
        # Lineage, not identity: a record version does not make a new person.
        resource_version_id=ev.target_version_id if ev.kind != "contained" else None,
    )
    # Both a Patient and a Practitioner reference denote a PERSON. "patient" and
    # "practitioner" are anti-rigid roles, and entity_kind is an identity criterion,
    # so neither may appear here (DR-010). The role is carried by a Role individual.
    # Patient/c7 and Practitioner/c7 still stay distinct: resource_type is also a
    # key input, which is record provenance, not a claim about the person's nature.
    kind = "person"
    outcome = svc.resolve(
        IdentityRequest(ev.raw_reference, person_types, (evidence,), entity_kind=kind,
                        referring_resource_url=ctx.canonical_url)
    )
    if not outcome.is_resolved:
        raise ReferenceNotAPerson(outcome.reason_code, outcome.reason)
    return outcome.unwrap()


def quality_iri(svc, person, quality_class: str, system: str, code: str,
                canonical_url: str, version_id: str, effective: Optional[str]):
    from fhir_sulo.identity import QualityRequest

    return svc.resolve_quality(
        QualityRequest(
            person=person,
            quality_class_iri=quality_class,
            observable_system=system,
            observable_code=code,
            source_resource_canonical_url=canonical_url,
            source_resource_version_id=version_id,
            effective_time=effective,
        )
    )


def unit_iri(term_svc, system: str, code: str, dimension: str) -> str:
    from fhir_sulo.terminology import UnitRef

    return term_svc.resolve_unit(UnitRef(system, code), expected_dimension=dimension).unwrap().unit_iri
