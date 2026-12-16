import uuid

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.scoring.constants import AIQIF_INDICATOR_CHOICES, PILLAR_CHOICES


class ActiveFactManager(models.Manager):
    def get_queryset(self):
        return super().get_queryset().filter(retired_at__isnull=True)


class ExtractedFact(models.Model):
    objects = ActiveFactManager()
    all_objects = models.Manager()
    retired_at = models.DateTimeField(null=True, blank=True, db_index=True)
    source_review_required = models.BooleanField(default=False)

    class Status(models.TextChoices):
        EXTRACTED = 'extracted', 'Extracted'
        CONFIRMED = 'confirmed', 'Confirmed'
        CORRECTED = 'corrected', 'Corrected'
        REJECTED = 'rejected', 'Rejected'
        EVIDENCE_REQUESTED = 'evidence_requested', 'Evidence Requested'

    class DataType(models.TextChoices):
        STRING = 'string', 'String'
        NUMBER = 'number', 'Number'
        PERCENTAGE = 'percentage', 'Percentage'
        BOOLEAN = 'boolean', 'Boolean'
        DATE = 'date', 'Date'
        CURRENCY = 'currency', 'Currency'
        LIST = 'list', 'List'

    class AIQIFMappingStatus(models.TextChoices):
        """Where the fact's AI-QIF category tags (`aiqif_mappings`) stand."""
        PENDING = 'pending', 'Not yet mapped'
        MAPPED = 'mapped', 'Mapped'
        NEEDS_REVIEW = 'needs_review', 'Needs review'
        UNMAPPED = 'unmapped', 'Unmapped'
        #: Not AI evidence (apps/facts/aiqif_tagging.py): no indicator to review.
        CONTEXT = 'context', 'Context'
        PROFILE = 'profile', 'Institution profile'

    class FactKind(models.TextChoices):
        """What the fact is for (apps/facts/aiqif_tagging.py). Only AI evidence can cover an AI-QIF indicator."""
        AI_EVIDENCE = 'ai_evidence', 'AI evidence'
        CONTEXT = 'context', 'Context'
        PROFILE = 'profile', 'Institution profile'

    class ProfileField(models.TextChoices):
        """Which part of the benchmark profile a profile fact describes (assessments.BenchmarkProfile)."""
        INSTITUTION_TYPE = 'institution_type', 'Institution type'
        AUTONOMOUS_STATUS = 'autonomous_status', 'Autonomous status'
        APPROVAL_BODY = 'approval_body', 'Approval body'
        PROGRAMME = 'programme', 'Programme offered'
        OTHER = 'other', 'Other'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    sprint = models.ForeignKey('sprints.Sprint', on_delete=models.CASCADE, related_name='facts')
    # The document this fact was extracted from during processing (set once,
    # by the pipeline). `source_document` below is the *current* evidence
    # citation for the value, which a correction can point at a different
    # document without rewriting the extraction lineage.
    document = models.ForeignKey(
        'documents.Document', on_delete=models.SET_NULL, null=True, blank=True, related_name='extracted_facts',
    )
    field_name = models.CharField(max_length=255)
    field_key = models.CharField(max_length=150)
    # Nullable: a correction can legitimately set a fact to "unknown"/null
    # rather than a value -- see FactCorrectSerializer's explicit-null case.
    value = models.JSONField(null=True, blank=True)
    normalized_value = models.JSONField(null=True, blank=True)
    #: The value exactly as the extractor returned it ("5638.56"), kept apart from the parsed `value`; blank on
    #: facts extracted before it existed. Verification compares it -- not only the parsed number -- with the page.
    value_text = models.CharField(max_length=255, blank=True)
    data_type = models.CharField(max_length=20, choices=DataType.choices, default=DataType.STRING)
    pillar = models.CharField(max_length=64, choices=PILLAR_CHOICES, blank=True)
    owner_role = models.CharField(max_length=50, blank=True)
    source_document = models.ForeignKey(
        'documents.Document', on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
    )
    source_page = models.CharField(max_length=50, blank=True)
    source_snippet = models.TextField(blank=True)
    confidence_score = models.FloatField(
        default=0, validators=[MinValueValidator(0), MaxValueValidator(1)],
    )
    confidence_reason = models.TextField(blank=True)
    extraction_method = models.CharField(max_length=100, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.EXTRACTED)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    # Who is expected to review it and by when (apps/facts/ownership.py). `owner_role` is the role
    # responsible; the assignee is one person of that role (or an Institution Admin). Assigning never
    # widens who may act -- that stays the ownership rule.
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='assigned_facts',
    )
    assigned_at = models.DateTimeField(null=True, blank=True)
    due_date = models.DateField(null=True, blank=True)
    # The fact's AI-QIF category tags live in FactAIQIFMapping; this is their
    # summary: MAPPED (at least one confident indicator), NEEDS_REVIEW (only
    # low-confidence ones), UNMAPPED (the AI found no clear indicator),
    # PENDING (extracted before mapping existed). Category only -- unlike
    # `pillar`, nothing in CRI scoring reads it.
    aiqif_mapping_status = models.CharField(
        max_length=20, choices=AIQIFMappingStatus.choices, default=AIQIFMappingStatus.PENDING,
    )
    # -- automatic AI-QIF tagging (apps/facts/aiqif_tagging.py) --------------------------------------
    #: '' = not classified yet (extracted before kinds existed; `retag_aiqif_facts` classifies it).
    fact_kind = models.CharField(max_length=20, choices=FactKind.choices, blank=True)
    #: The NAAC metric the fact reports ("2.1.2"), only when it appears in the text it came from.
    naac_metric = models.CharField(max_length=20, blank=True)
    #: Profile facts: which profile field, and the matching code from the closed lists (blank if none fits).
    profile_field = models.CharField(max_length=30, choices=ProfileField.choices, blank=True)
    profile_code = models.CharField(max_length=60, blank=True)
    #: True while the fact needs a Super Admin decision: possibly AI evidence filed as context/profile,
    #: AI evidence with no indicator, or not classified yet. Part of the expert queue.
    kind_needs_check = models.BooleanField(default=False)
    #: Set when a Super Admin decided the kind; re-extraction then keeps it.
    kind_reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
    )
    kind_reviewed_at = models.DateTimeField(null=True, blank=True)
    #: What tagging left out and why ([{kind, detail}]) -- dropped tags, a discarded NAAC metric, ...
    tagging_notes = models.JSONField(default=list, blank=True)

    # -- provenance and verification (apps/facts/verification/) ------------------------------------------
    class ValueOrigin(models.TextChoices):
        EXTRACTED = 'extracted', 'Read from the document'
        CALCULATED = 'calculated', 'Calculated from cited inputs'
        SUBMITTED = 'submitted', 'Submitted as evidence'
        CORRECTED = 'corrected', 'Corrected by a reviewer'

    class VerificationStatus(models.TextChoices):
        VERIFIED = 'verified', 'Verified'
        NEEDS_REVIEW = 'needs_review', 'Needs review'
        INVALID = 'invalid', 'Invalid'
        CONFLICTING = 'conflicting', 'Conflicting'

    #: The value and citation as first recorded (set once at creation, never overwritten; null on facts created
    #: before this existed -- their first FactReviewHistory row's original_value holds it).
    original_value = models.JSONField(null=True, blank=True)
    original_source_document = models.ForeignKey(
        'documents.Document', on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
    )
    original_source_page = models.CharField(max_length=50, blank=True)
    original_source_snippet = models.TextField(blank=True)
    value_origin = models.CharField(max_length=20, choices=ValueOrigin.choices, blank=True)
    #: A calculated value's formula, inputs (each with document version, page, quote) and included / excluded
    #: categories (verification/derived.py). {} = read directly.
    derivation = models.JSONField(default=dict, blank=True)
    #: What the value measures as the extractor stated it ({period, population, includes, excludes}); the
    #: verification reads the deterministic parts itself (verification/scope.py).
    scope = models.JSONField(default=dict, blank=True)
    #: The latest verification (a FactVerification row holds each run in full). '' = never verified.
    verification_status = models.CharField(max_length=20, choices=VerificationStatus.choices, blank=True)
    grounding_status = models.CharField(max_length=30, blank=True)
    validation_status = models.CharField(max_length=20, blank=True)
    cross_source_status = models.CharField(max_length=20, blank=True)
    risk_level = models.CharField(max_length=10, blank=True)
    #: What the automation policy did or would do (verification/policy.py): auto_verified, precedent,
    #: would_auto_verify, would_precedent, review, not_applicable.
    automation_decision = models.CharField(max_length=20, blank=True)
    automation_reason = models.TextField(blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        base_manager_name = 'all_objects'
        default_manager_name = 'objects'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.field_key} ({self.status})'


class FactVerification(models.Model):
    """One run of the shared verification pipeline (apps/facts/verification/engine.py) on one fact -- append-only.

    Holds the value and citation exactly as checked, and four separate results that are never blended:
    `extraction_confidence` (the model's estimate it read the value correctly), `grounding` (whether the citation
    and quote match the stored page text -- deterministic), `validation` (deterministic type / range / arithmetic
    checks) and `cross_source` (whether comparable facts agree). `ai_assessments` holds any AI-assisted
    judgement, labelled as such; it never decides the outcome."""

    class Source(models.TextChoices):
        EXTRACTION = 'extraction', 'Document extraction'
        EVIDENCE = 'evidence', 'Evidence submission'
        CORRECTION = 'correction', 'Correction proposal'
        REVERIFY = 'reverify', 'Re-verification'
        CONFLICT = 'conflict', 'Conflict refresh'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    fact = models.ForeignKey(ExtractedFact, on_delete=models.CASCADE, related_name='verifications')
    sprint = models.ForeignKey('sprints.Sprint', on_delete=models.CASCADE, related_name='fact_verifications')
    source = models.CharField(max_length=20, choices=Source.choices)
    mode = models.CharField(max_length=10)
    outcome = models.CharField(max_length=20, choices=ExtractedFact.VerificationStatus.choices)
    reason = models.TextField(blank=True)
    #: Every reason behind the outcome (the first is `reason`).
    reasons = models.JSONField(default=list, blank=True)
    value = models.JSONField(null=True, blank=True)
    citation = models.JSONField(default=dict, blank=True)
    extraction_confidence = models.FloatField(null=True, blank=True)
    grounding = models.JSONField(default=dict, blank=True)
    validation = models.JSONField(default=dict, blank=True)
    derivation = models.JSONField(default=dict, blank=True)
    cross_source = models.JSONField(default=dict, blank=True)
    #: A numeric value checked against the cited page text (verification/numeric.py): source text, parsed number,
    #: unit as printed, and whether the document shows that number -- separate from grounding and validation.
    numeric = models.JSONField(default=dict, blank=True)
    scope = models.JSONField(default=dict, blank=True)
    ai_assessments = models.JSONField(default=list, blank=True)
    risk_level = models.CharField(max_length=10, blank=True)
    precedent = models.JSONField(null=True, blank=True)
    automation_decision = models.CharField(max_length=20, blank=True)
    automation_reason = models.TextField(blank=True)
    blockers = models.JSONField(default=list, blank=True)
    policy_version = models.CharField(max_length=40, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['sprint', 'outcome']), models.Index(fields=['fact', '-created_at'])]

    def __str__(self):
        return f'{self.fact_id} {self.outcome} ({self.source})'


class FactCorrectionProposal(models.Model):
    """A correction to a reviewed fact, submitted by someone allowed to act on it, with a reason and its source.
    The fact is unchanged until a *different* authorized reviewer approves (apps/facts/verification/corrections.py);
    every step is a FactReviewHistory row. Only an approved proposal changes the fact, its gaps, and -- at the next
    recalculation -- the CRI."""

    class Status(models.TextChoices):
        PENDING = 'pending', 'Awaiting approval'
        APPROVED = 'approved', 'Approved'
        REJECTED = 'rejected', 'Rejected'
        WITHDRAWN = 'withdrawn', 'Withdrawn'
        STALE = 'stale', 'Superseded (the fact changed)'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    fact = models.ForeignKey(ExtractedFact, on_delete=models.CASCADE, related_name='correction_proposals')
    sprint = models.ForeignKey('sprints.Sprint', on_delete=models.CASCADE, related_name='fact_corrections')
    value_before = models.JSONField(null=True, blank=True)
    status_before = models.CharField(max_length=20, choices=ExtractedFact.Status.choices)
    proposed_value = models.JSONField(null=True, blank=True)
    reason = models.TextField()
    source_document = models.ForeignKey('documents.Document', on_delete=models.PROTECT, null=True, blank=True,
                                        related_name='+')
    source_page = models.CharField(max_length=50, blank=True)
    source_snippet = models.TextField(blank=True)
    derivation = models.JSONField(default=dict, blank=True)
    #: The verification of the proposed value against its cited source (advisory for the approver).
    verification = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                                     related_name='+')
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name='+')
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(fields=['fact'], condition=models.Q(status='pending'),
                                    name='one_pending_correction_per_fact'),
        ]

    def __str__(self):
        return f'Correction of {self.fact_id} ({self.status})'


class ActiveMappingManager(models.Manager):
    def get_queryset(self):
        return super().get_queryset().filter(fact__retired_at__isnull=True)


class FactAIQIFMapping(models.Model):
    """One AI-QIF key indicator a fact is evidence for, with why and how
    sure. A fact can support several indicators (one row each), or none.

    A category tag only: it says what the fact is about, never how mature
    the institution is. The Raw CRI scores `ExtractedFact.pillar`/`field_key`
    and never reads it. AI-QIF evidence coverage (scoring/services/coverage.py)
    counts a tag only once a reviewer has confirmed it (`review_status`) on a
    confirmed/corrected fact -- the AI's own `status` never counts.
    The fact's source document, page and quote stay on the fact itself."""

    objects = ActiveMappingManager()
    all_objects = models.Manager()

    class Status(models.TextChoices):
        MAPPED = 'mapped', 'Mapped'
        NEEDS_REVIEW = 'needs_review', 'Needs review'

    class ReviewStatus(models.TextChoices):
        UNREVIEWED = 'unreviewed', 'Not reviewed'
        CONFIRMED = 'confirmed', 'Confirmed by a reviewer'
        REJECTED = 'rejected', 'Rejected by a reviewer'

    class Relationship(models.TextChoices):
        """How the fact supports the indicator (the NAAC -> AI-QIF crosswalk's vocabulary). Contextual never
        counts toward coverage."""
        DIRECT = 'direct', 'Direct'
        SUPPORTING = 'supporting', 'Supporting'
        CONTEXTUAL = 'contextual', 'Contextual'

    class Source(models.TextChoices):
        CROSSWALK = 'crosswalk', 'NAAC crosswalk'
        AI = 'ai', 'AI suggestion'
        EXPERT = 'expert', 'Added by an expert'
        #: Added because an expert confirmed this indicator for the same field before (aiqif_tagging.Precedents).
        PRECEDENT = 'precedent', 'Earlier expert decision'

    class AutoDecision(models.TextChoices):
        """Why the rules decided the tag without a person (aiqif_tagging.py); '' = they did not."""
        RULES = 'accepted_rules', 'Accepted: confident AI tag of the same criterion'
        CROSSWALK = 'accepted_crosswalk', 'Accepted: NAAC crosswalk'
        PRECEDENT = 'accepted_precedent', 'Accepted: matches an earlier expert decision'
        AI_CHECK = 'accepted_ai_check', 'Accepted: confirmed by an AI second opinion'
        REJECTED_PRECEDENT = 'rejected_precedent', 'Rejected: an expert rejected it for this field before'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    fact = models.ForeignKey(ExtractedFact, on_delete=models.CASCADE, related_name='aiqif_mappings')
    # Always the criterion the indicator belongs to (AIQIF_INDICATORS).
    criterion = models.CharField(max_length=64, choices=PILLAR_CHOICES)
    indicator_code = models.CharField(max_length=20, choices=AIQIF_INDICATOR_CHOICES)
    reason = models.TextField()
    confidence = models.FloatField(validators=[MinValueValidator(0), MaxValueValidator(1)])
    status = models.CharField(max_length=20, choices=Status.choices)
    # A person's decision on the tag (the AI's `status` is only its confidence).
    review_status = models.CharField(max_length=20, choices=ReviewStatus.choices, default=ReviewStatus.UNREVIEWED)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.TextField(blank=True)
    relationship = models.CharField(max_length=20, choices=Relationship.choices, default=Relationship.SUPPORTING)
    source = models.CharField(max_length=20, choices=Source.choices, default=Source.AI)
    #: Accepted by the rules without a person (aiqif_tagging.py): crosswalk tags, and confident AI tags of
    #: the fact's own criterion. A person's rejection still wins.
    auto_accepted = models.BooleanField(default=False)
    #: The framework / release the crosswalk tag came from ("AI-QIF v1.0").
    framework_version = models.CharField(max_length=60, blank=True)
    #: How the rules decided it without a person, and in words why (precedent, AI second opinion, ...).
    auto_decision = models.CharField(max_length=30, choices=AutoDecision.choices, blank=True)
    auto_reason = models.TextField(blank=True)
    #: Set when a Super Admin reopened the decision or edited the mapping without deciding it: the tag waits in
    #: the expert queue until confirmed or rejected again (cleared then). Earlier decisions stay in the fact's
    #: review history (aiqif_tagging.reopen_tag / edit_tag); re-extraction never removes a pending tag.
    pending_since = models.DateTimeField(null=True, blank=True)
    pending_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
    )
    pending_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        base_manager_name = 'all_objects'
        default_manager_name = 'objects'
        ordering = ['-confidence', 'indicator_code']
        constraints = [
            models.UniqueConstraint(fields=['fact', 'indicator_code'], name='unique_aiqif_indicator_per_fact'),
        ]

    def __str__(self):
        return f'{self.fact_id} -> {self.indicator_code} ({self.status})'


class FactReviewHistory(models.Model):
    """One row per review action taken on a Fact -- confirm, correct, reject,
    or request-evidence. `original_value` is always the fact's value
    immediately before this action, so the full chain of history rows
    reconstructs everything a fact has ever been, all the way back to what
    was first extracted; nothing is ever overwritten or discarded.
    """
    class Action(models.TextChoices):
        CONFIRMED = 'confirmed', 'Confirmed'
        CORRECTED = 'corrected', 'Corrected'
        REJECTED = 'rejected', 'Rejected'
        EVIDENCE_REQUESTED = 'evidence_requested', 'Evidence Requested'
        #: An evidence request was withdrawn and the fact's earlier status restored (EvidenceRequest).
        REQUEST_WITHDRAWN = 'request_withdrawn', 'Evidence Request Withdrawn'
        #: The fact's AI-QIF category tags were confirmed in bulk (a removed action; kept for existing history).
        AIQIF_TAGS_CONFIRMED = 'aiqif_tags_confirmed', 'AI-QIF Tags Confirmed'
        #: Expert queue (apps/facts/aiqif_tagging.py): a tag confirmed / rejected, a tag added, the kind decided.
        AIQIF_TAG_REVIEWED = 'aiqif_tag_reviewed', 'AI-QIF Tag Reviewed'
        AIQIF_TAG_ADDED = 'aiqif_tag_added', 'AI-QIF Tag Added'
        AIQIF_TAG_EDITED = 'aiqif_tag_edited', 'AI-QIF Tag Edited'
        AIQIF_TAG_REOPENED = 'aiqif_tag_reopened', 'AI-QIF Tag Review Reopened'
        FACT_KIND_CHANGED = 'fact_kind_changed', 'Fact Kind Decided'
        #: Assigned / reassigned / unassigned; new_value = {"from", "to", "due_date"} (ownership.assign).
        ASSIGNED = 'assigned', 'Assigned'
        #: A correction was proposed / its proposal rejected (FactCorrectionProposal); an approval is CORRECTED.
        CORRECTION_PROPOSED = 'correction_proposed', 'Correction Proposed'
        CORRECTION_REJECTED = 'correction_rejected', 'Correction Rejected'
        SOURCE_REPAIRED = 'source_repaired', 'Source quotation repaired by rules'

    class DecisionSource(models.TextChoices):
        """Who decided: '' = a person (and every row from before this existed)."""
        PERSON = 'person', 'A person'
        RULE = 'rule', 'Verification rules'
        PRECEDENT = 'precedent', 'An earlier reviewer decision'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    fact = models.ForeignKey(ExtractedFact, on_delete=models.CASCADE, related_name='review_history')
    action = models.CharField(max_length=20, choices=Action.choices)
    decision_source = models.CharField(max_length=10, choices=DecisionSource.choices, blank=True)
    #: Structured detail: the verification behind an automatic decision, the precedent it reused (with who made
    #: the original decision), a proposal id, or {"overrides_auto": true} when a person reverses the rules.
    details = models.JSONField(default=dict, blank=True)
    # Both nullable: `original_value` mirrors whatever `fact.value` was at
    # the time (itself nullable -- see ExtractedFact.value), and `new_value`
    # is unset for confirm/reject/evidence-request, or an explicit null for
    # a correction that sets the fact to "unknown".
    original_value = models.JSONField(null=True, blank=True)
    new_value = models.JSONField(null=True, blank=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
    )
    reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name_plural = 'Fact review histories'

    def __str__(self):
        return f'{self.fact_id} — {self.action}'


class EvidenceRequest(models.Model):
    """A reviewer's request for evidence behind one fact, from request to an explicit resolution.

    Lifecycle (apps/facts/evidence_requests.py; every step is an EvidenceRequestEvent):
    open -> submitted (the assigned user linked a document) -> accepted / accepted_corrected
    (the reviewer confirmed or corrected the fact with that citation) or returned / open (the
    evidence was rejected); withdrawn at any point before resolution. Only a reviewer's decision
    resolves a request -- never an upload, an extraction or the AI. Only the fact's own
    confirmed/corrected status feeds the CRI, at the next recalculation."""

    class Status(models.TextChoices):
        OPEN = 'open', 'Open'
        SUBMITTED = 'submitted', 'Evidence submitted'
        PROCESSING = 'processing', 'Evidence processing'
        READY_FOR_REVIEW = 'ready_for_review', 'Ready for review'
        RETURNED = 'returned', 'Returned for more evidence'
        ACCEPTED = 'accepted', 'Accepted (fact confirmed)'
        ACCEPTED_CORRECTED = 'accepted_corrected', 'Accepted with correction'
        WITHDRAWN = 'withdrawn', 'Withdrawn'

    UNRESOLVED = (Status.OPEN, Status.SUBMITTED, Status.PROCESSING, Status.READY_FOR_REVIEW, Status.RETURNED)

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    sprint = models.ForeignKey('sprints.Sprint', on_delete=models.CASCADE, related_name='evidence_requests')
    fact = models.ForeignKey(ExtractedFact, on_delete=models.CASCADE, related_name='evidence_requests')
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                                     related_name='+')
    #: The fact's owner role when requested -- a hint for choosing a person, never the assignee itself.
    suggested_owner_role = models.CharField(max_length=50, blank=True)
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name='assigned_evidence_requests')
    description = models.TextField(help_text='What evidence is needed and why.')
    evidence_needed = models.TextField(blank=True)
    reason = models.TextField(blank=True)
    due_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    #: The fact's status before the request, restored if the request is withdrawn.
    fact_status_before = models.CharField(max_length=20, choices=ExtractedFact.Status.choices)
    resolution_note = models.TextField(blank=True)
    resolved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name='+')
    resolved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(fields=['fact'], condition=models.Q(
                status__in=['open', 'submitted', 'processing', 'ready_for_review', 'returned']),
                                    name='one_unresolved_evidence_request_per_fact'),
        ]

    def __str__(self):
        return f'Evidence for {self.fact_id} ({self.status})'

    @property
    def is_resolved(self):
        return self.status not in self.UNRESOLVED


class EvidenceRequestDocument(models.Model):
    """One document or text submission for a request, its AI triage, and the reviewer's decision."""

    class Status(models.TextChoices):
        SUBMITTED = 'submitted', 'Awaiting review'
        ACCEPTED = 'accepted', 'Accepted'
        RETURNED = 'returned', 'Returned for more evidence'
        REJECTED = 'rejected', 'Rejected'

    class AnalysisStatus(models.TextChoices):
        PENDING = 'pending', 'Submitted'
        PROCESSING = 'processing', 'Processing'
        READY = 'ready', 'Ready for review'
        FAILED = 'failed', 'Processing failed'

    class AnalysisOutcome(models.TextChoices):
        SUPPORTS = 'supports', 'Supports the fact'
        CONTRADICTS = 'contradicts', 'Contradicts the fact'
        DOES_NOT_ADDRESS = 'does_not_address', 'Does not address the fact'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    request = models.ForeignKey(EvidenceRequest, on_delete=models.CASCADE, related_name='evidence')
    document = models.ForeignKey('documents.Document', on_delete=models.PROTECT, null=True, blank=True,
                                 related_name='evidence_links')
    submitted_text = models.TextField(blank=True)
    source_context = models.TextField(blank=True)
    uploaded_for_request = models.BooleanField(default=False)
    source_page = models.CharField(max_length=50, blank=True)
    source_snippet = models.TextField(blank=True)
    note = models.TextField(blank=True)
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                                     related_name='+')
    analysis_status = models.CharField(max_length=20, choices=AnalysisStatus.choices,
                                       default=AnalysisStatus.PENDING)
    analysis_outcome = models.CharField(max_length=24, choices=AnalysisOutcome.choices, blank=True)
    analysis_summary = models.TextField(blank=True)
    analysis_quote = models.TextField(blank=True)
    analysis_page_number = models.PositiveIntegerField(null=True, blank=True)
    analysis_document_reference = models.CharField(max_length=255, blank=True)
    analysis_suggested_value = models.JSONField(null=True, blank=True)
    analysis_confidence = models.FloatField(null=True, blank=True,
                                            validators=[MinValueValidator(0), MaxValueValidator(1)])
    analysis_error = models.TextField(blank=True, help_text='The latest AI assessment error (kept until a success).')
    #: The submission's readable page text as first read ([{page_number, text}]), so a retried AI assessment never
    #: reads / OCRs the document again. Empty for pasted text (submitted_text is the source) and until first read.
    source_pages = models.JSONField(default=list, blank=True)
    #: Deterministic check of the AI assessment's citation (verification.engine.verify_evidence_link): is the quote
    #: on the stated page, and does it state the suggested value? Advisory for the reviewer; decides nothing.
    verification = models.JSONField(default=dict, blank=True)
    #: AI assessment runs started (the first one plus retries), and reviewer-requested retries.
    analysis_attempts = models.PositiveSmallIntegerField(default=0)
    analysis_retry_count = models.PositiveSmallIntegerField(default=0)
    analysis_started_at = models.DateTimeField(null=True, blank=True)
    analysis_finished_at = models.DateTimeField(null=True, blank=True)
    analysis_retry_requested_at = models.DateTimeField(null=True, blank=True)
    analysis_retry_requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                                                    blank=True, related_name='+')
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.SUBMITTED)
    review_reason = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name='+')
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']
        constraints = [
            models.CheckConstraint(
                check=(models.Q(document__isnull=False, submitted_text='') |
                           (models.Q(document__isnull=True) & ~models.Q(submitted_text=''))),
                name='evidence_request_document_or_text',
            ),
        ]


class EvidenceRequestEvent(models.Model):
    """Append-only audit trail of one evidence request -- never edited or deleted."""

    class Action(models.TextChoices):
        CREATED = 'created', 'Requested'
        ASSIGNED = 'assigned', 'Assigned'
        COMMENTED = 'commented', 'Comment'
        EVIDENCE_SUBMITTED = 'evidence_submitted', 'Evidence submitted'
        ANALYSIS_STARTED = 'analysis_started', 'AI assessment started'
        ANALYSIS_COMPLETED = 'analysis_completed', 'AI assessment completed'
        ANALYSIS_FAILED = 'analysis_failed', 'AI assessment failed'
        ANALYSIS_RETRY = 'analysis_retry', 'AI assessment retry requested'
        EVIDENCE_RETURNED = 'evidence_returned', 'Evidence returned for more'
        EVIDENCE_REJECTED = 'evidence_rejected', 'Evidence rejected'
        FACT_UPDATED = 'fact_updated', 'Fact updated from accepted evidence'
        GAPS_RESOLVED = 'gaps_resolved', 'Related gaps resolved'
        ACCEPTED = 'accepted', 'Accepted, fact confirmed'
        ACCEPTED_CORRECTED = 'accepted_corrected', 'Accepted with correction'
        WITHDRAWN = 'withdrawn', 'Withdrawn'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    request = models.ForeignKey(EvidenceRequest, on_delete=models.CASCADE, related_name='events')
    action = models.CharField(max_length=24, choices=Action.choices)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='+')
    note = models.TextField(blank=True)
    #: Action details, e.g. {"from": user, "to": user}, {"document_id": ...}, {"status": "returned"}.
    data = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']


class EvidenceAssignmentNotification(models.Model):
    """In-app notice to the person an evidence request was assigned to (flow audit, Section B, 16 Dec 2026).

    One per ASSIGNED event, written in the same transaction as the assignment, so it exists only once the request and
    assignment are saved, and a retried call cannot make a second one. A notice whose request has since been
    reassigned to someone else is no longer listed for its old recipient."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                  related_name='evidence_notifications')
    request = models.ForeignKey(EvidenceRequest, on_delete=models.CASCADE, related_name='notifications')
    event = models.OneToOneField(EvidenceRequestEvent, on_delete=models.CASCADE, related_name='notification')
    evidence_needed = models.TextField(blank=True)
    due_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['recipient', 'read_at'])]


class ReviewBatch(models.Model):
    """One persisted initial question set per sprint. Answering never refills it.

    Cases include overflow with initial=False; explicit follow-up is separate from
    the initial budget. Case inputs/revisions are frozen for stale-write checks.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    sprint = models.OneToOneField('sprints.Sprint', on_delete=models.CASCADE, related_name='review_batch')
    cases = models.JSONField(default=list)
    decisions = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
