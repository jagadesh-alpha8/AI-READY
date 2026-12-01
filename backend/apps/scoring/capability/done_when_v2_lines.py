"""The completion lines, version 2 (1 Dec 2026): one per rubric requirement, in the reports' management register.

Each line completes "Complete when ..." (lower-case start, full stop). A second practice of a stage (F2, A2, O2) may
point back at the first ("that priority"); the reports replace such a line with the practice's stand-alone sentence
when it prints alone (presentation._standalone). Each line asks for exactly what its requirement asks: the same
object, every qualifier (named, completed, stated, verified, repeated), the same comparison; nothing weaker, nothing
stricter. build_done_when_v2() writes done_when_v2.json with each requirement's sentence hash.
"""

LINES = {
    # C1.1 Digital and AI strategy
    'AIQIF-C1.1.F1': 'an approved institutional plan sets out a digital or AI priority.',
    'AIQIF-C1.1.F2': 'a person or office is assigned responsibility for that priority.',
    'AIQIF-C1.1.A1': 'delivery records show an AI initiative in operation in a named institutional function.',
    'AIQIF-C1.1.A2': 'a review of the institution’s portfolio of initiatives records a decision on an AI initiative.',
    'AIQIF-C1.1.O1': 'a completed portfolio review compares a measured result with its stated objective.',
    'AIQIF-C1.1.O2': 'a later record evaluates the effect of a decision taken in that portfolio review.',
    # C1.2 Governance and accountability
    'AIQIF-C1.2.F1': 'an institutional body holds authority over the relevant digital or AI decisions.',
    'AIQIF-C1.2.F2': 'a defined route exists for escalating those decisions.',
    'AIQIF-C1.2.A1': 'a dated decision of a governing body concerns an AI use that is in operation.',
    'AIQIF-C1.2.A2': 'an action assigned by a governing body has a recorded follow-up.',
    'AIQIF-C1.2.O1': 'a review evaluates the performance of governance against a named incident or delivery result.',
    'AIQIF-C1.2.O2': 'a follow-up checks that a revised governance rule has been implemented.',
    # C1.3 Investment and resource planning
    'AIQIF-C1.3.F1': 'a commitment of resources supports computing, teaching or innovation capacity relevant to '
                     'digital or AI work.',
    'AIQIF-C1.3.F2': 'the allocation decision names the group or function it is intended to benefit.',
    'AIQIF-C1.3.A1': 'a review compares the resources committed with a named delivery need.',
    'AIQIF-C1.3.A2': 'a resource decision responds to a documented shortfall in capacity.',
    'AIQIF-C1.3.O1': 'a completed review compares a stated resource cost with a measured benefit or capacity result.',
    'AIQIF-C1.3.O2': 'a follow-up evaluates the effect of a change in resource allocation.',
    # C1.4 Adoption and change
    'AIQIF-C1.4.F1': 'a process is in place for introducing a digital service or teaching tool.',
    'AIQIF-C1.4.F2': 'users of that service or tool have a designated contact for support.',
    'AIQIF-C1.4.A1': 'usage records show repeated use of the service or tool within its named deployment scope.',
    'AIQIF-C1.4.A2': 'a support action responds to a documented barrier to adoption.',
    'AIQIF-C1.4.O1': 'a completed review compares adoption with an explicit target.',
    'AIQIF-C1.4.O2': 'a follow-up evaluates a change in adoption or in users’ experience.',
    # C2.1 Responsible AI policy
    'AIQIF-C2.1.F1': 'guidance in force at the institution addresses the use of AI explicitly.',
    'AIQIF-C2.1.F2': 'that guidance sets a limit on unsafe or inappropriate use of AI.',
    'AIQIF-C2.1.A1': 'a check at the deployment of an AI tool, or at the onboarding of a user, applies a requirement '
                     'of the AI policy.',
    'AIQIF-C2.1.A2': 'a review of sampled AI use records how an exception to the policy was handled.',
    'AIQIF-C2.1.O1': 'a review of the policy evaluates a named incident or assurance finding.',
    'AIQIF-C2.1.O2': 'a follow-up tests the effect of a revised control on responsible AI use.',
    # C2.2 Risk, privacy and security governance
    'AIQIF-C2.2.F1': 'responsibility for the personal or sensitive data the institution holds is assigned to a '
                     'person or office.',
    'AIQIF-C2.2.F2': 'an access-control procedure covers the relevant information system.',
    'AIQIF-C2.2.A1': 'a risk assessment covers a named AI use that is in operation.',
    'AIQIF-C2.2.A2': 'a recorded risk decision responds to a named change in access or in a supplier.',
    'AIQIF-C2.2.O1': 'a completed risk review compares the level of exposure with a stated risk criterion.',
    'AIQIF-C2.2.O2': 'a follow-up tests whether an implemented remediation is effective.',
    # C2.3 Model, data and lifecycle governance
    'AIQIF-C2.3.F1': 'an inventory lists the AI services in use within the part of the institution assessed.',
    'AIQIF-C2.3.F2': 'each service in that inventory has a person or office assigned responsibility for it.',
    'AIQIF-C2.3.A1': 'an evaluation record concerns an actual release of, or change to, an AI service.',
    'AIQIF-C2.3.A2': 'a change record states the provenance of that service’s data.',
    'AIQIF-C2.3.O1': 'monitoring after a release compares the service’s behaviour in operation with a stated '
                     'evaluation criterion.',
    'AIQIF-C2.3.O2': 'a rollback or retirement exercise records its observed result.',
    # C2.4 Human oversight and assurance
    'AIQIF-C2.4.F1': 'a named AI use with significant consequences for people has a defined route for human '
                     'intervention.',
    'AIQIF-C2.4.F2': 'people affected by that use have a route for reporting errors or appealing.',
    'AIQIF-C2.4.A1': 'a record shows human oversight of an AI use with significant consequences that is in operation.',
    'AIQIF-C2.4.A2': 'an assurance test examines a specified failure or fairness risk in that use.',
    'AIQIF-C2.4.O1': 'a reviewer independent of the delivery decision evaluates a named harm or oversight result.',
    'AIQIF-C2.4.O2': 'a follow-up tests the effect of a change to oversight.',
    # C3.1 Curriculum integration
    'AIQIF-C3.1.F1': 'an approved syllabus includes substantive AI or machine-learning content.',
    'AIQIF-C3.1.F2': 'an explicit learning objective covers that AI or machine-learning content.',
    'AIQIF-C3.1.A1': 'teaching records show substantive AI content delivered to a named programme group.',
    'AIQIF-C3.1.A2': 'assessed student work shows attainment against an explicit AI learning criterion.',
    'AIQIF-C3.1.O1': 'a completed course review compares AI learning attainment with a stated objective.',
    'AIQIF-C3.1.O2': 'a later assessment evaluates the effect of a curriculum revision.',
    # C3.2 AI literacy across disciplines
    'AIQIF-C3.2.F1': 'an AI literacy learning offer is defined.',
    'AIQIF-C3.2.F2': 'a delivery route makes that offer available to a named group of learners.',
    'AIQIF-C3.2.A1': 'delivery records show an AI literacy activity for a named discipline.',
    'AIQIF-C3.2.A2': 'a support measure addresses a documented access or learning gap specific to a discipline.',
    'AIQIF-C3.2.O1': 'an assessment reports AI literacy attainment for a named discipline.',
    'AIQIF-C3.2.O2': 'a follow-up assessment evaluates the effect of targeted literacy support.',
    # C3.3 AI-enabled pedagogy and assessment
    'AIQIF-C3.3.F1': 'a course design specifies a learning or feedback activity supported by AI.',
    'AIQIF-C3.3.F2': 'instructions to learners define acceptable use of AI in that activity.',
    'AIQIF-C3.3.A1': 'course records show repeated use of a named AI-supported learning activity.',
    'AIQIF-C3.3.A2': 'an assessment check evaluates inappropriate dependence on AI in that activity.',
    'AIQIF-C3.3.O1': 'a completed evaluation compares learning or feedback results with a stated baseline.',
    'AIQIF-C3.3.O2': 'a follow-up evaluates the effect of a change to the design of the AI-supported learning.',
    # C3.4 Applied AI learning
    'AIQIF-C3.4.F1': 'a student project or laboratory route includes substantive AI work.',
    'AIQIF-C3.4.F2': 'a mentoring route is provided for that work.',
    'AIQIF-C3.4.A1': 'assessed project work shows an implemented AI application by a named student group.',
    'AIQIF-C3.4.A2': 'a moderation record checks students’ individual contributions to that work.',
    'AIQIF-C3.4.O1': 'a completed project review evaluates the work against an explicit capability criterion.',
    'AIQIF-C3.4.O2': 'after a change to mentoring or project design, later work is evaluated against a comparable '
                     'criterion.',
    # C4.1 Faculty AI literacy
    'AIQIF-C4.1.F1': 'an AI-focused learning activity for faculty has defined content.',
    'AIQIF-C4.1.F2': 'participation in an AI-focused learning activity is documented for a named faculty group.',
    'AIQIF-C4.1.A1': 'an assessment demonstrates the AI literacy of a named faculty group.',
    'AIQIF-C4.1.A2': 'a support measure addresses a documented gap in faculty AI literacy.',
    'AIQIF-C4.1.O1': 'a completed assessment compares faculty AI literacy with a stated competency criterion.',
    'AIQIF-C4.1.O2': 'a follow-up assessment evaluates the effect of a revision to faculty learning.',
    # C4.2 Role-based faculty capability
    'AIQIF-C4.2.F1': 'an AI learning offer for faculty is directed at a named academic role.',
    'AIQIF-C4.2.F2': 'a practice task develops a specific AI-related academic skill for that role.',
    'AIQIF-C4.2.A1': 'an assessed task relevant to the role demonstrates a faculty AI skill.',
    'AIQIF-C4.2.A2': 'a support action addresses a documented skill gap specific to the role.',
    'AIQIF-C4.2.O1': 'a sample of academic work demonstrates the assessed skill in application.',
    'AIQIF-C4.2.O2': 'a later evaluation of tasks tests the effect of a revision to the role’s learning pathway.',
    # C4.3 AI in academic practice
    'AIQIF-C4.3.F1': 'a record of faculty work shows AI used in an academic task.',
    'AIQIF-C4.3.F2': 'a defined step provides for human review of the AI-supported task.',
    'AIQIF-C4.3.A1': 'work samples show repeated AI use in a named faculty practice.',
    'AIQIF-C4.3.A2': 'a quality check evaluates the AI-supported academic work.',
    'AIQIF-C4.3.O1': 'a completed evaluation compares an academic quality, time or research result with a stated '
                     'baseline.',
    'AIQIF-C4.3.O2': 'a follow-up evaluates a change in practice made in response to a named failure.',
    # C4.4 Staff capability and change enablement
    'AIQIF-C4.4.F1': 'a learning offer on digital tools or workflows is directed at a named non-teaching staff role.',
    'AIQIF-C4.4.F2': 'staff applying that learning have a defined route to support.',
    'AIQIF-C4.4.A1': 'an assessed task demonstrates a relevant digital or AI skill for a named staff role.',
    'AIQIF-C4.4.A2': 'a support action addresses a documented error in a staff workflow.',
    'AIQIF-C4.4.O1': 'a completed evaluation compares staff task performance with a stated criterion for the role.',
    'AIQIF-C4.4.O2': 'a follow-up evaluates the effect of a change to staff training or support.',
    # C5.1 Student AI literacy
    'AIQIF-C5.1.F1': 'an AI literacy offer is accessible to a named group of students.',
    'AIQIF-C5.1.F2': 'a learning objective defines what that offer intends students to learn.',
    'AIQIF-C5.1.A1': 'delivery records show AI literacy provision to a named student cohort.',
    'AIQIF-C5.1.A2': 'a support measure addresses a documented gap in participation or attainment.',
    'AIQIF-C5.1.O1': 'an assessment reports students’ AI literacy attainment against an explicit criterion.',
    'AIQIF-C5.1.O2': 'a follow-up evaluates the effect of a change made to close an access or learning gap.',
    # C5.2 Advanced and role-specific skills
    'AIQIF-C5.2.F1': 'an advanced AI or machine-learning skills pathway is defined for a named group of students.',
    'AIQIF-C5.2.F2': 'the pathway includes a practical assessment task.',
    'AIQIF-C5.2.A1': 'student work demonstrates an advanced or role-specific AI skill against an explicit criterion.',
    'AIQIF-C5.2.A2': 'a change in delivery responds to specific feedback from employers or from the discipline.',
    'AIQIF-C5.2.O1': 'a completed review of the pathway evaluates a relevant skill or progression result.',
    'AIQIF-C5.2.O2': 'a later evaluation of tasks tests the effect of a revision to the pathway.',
    # C5.3 Student projects and portfolios
    'AIQIF-C5.3.F1': 'an AI project or portfolio opportunity is available to a named group of students.',
    'AIQIF-C5.3.F2': 'an evaluation criterion addresses students’ individual contributions to the project or '
                     'portfolio.',
    'AIQIF-C5.3.A1': 'a reviewed portfolio identifies the student’s substantive AI contribution.',
    'AIQIF-C5.3.A2': 'a moderation record evaluates a participating student’s project or portfolio.',
    'AIQIF-C5.3.O1': 'a completed evaluation assesses the quality of the AI work, or its value to real users, '
                     'against an explicit criterion.',
    'AIQIF-C5.3.O2': 'a follow-up evaluates the effect of a change to projects or mentoring.',
    # C5.4 Employability and career outcomes
    'AIQIF-C5.4.F1': 'an internship or career opportunity relevant to AI is documented.',
    'AIQIF-C5.4.F2': 'an eligibility rule sets out who can access the opportunity.',
    'AIQIF-C5.4.A1': 'a verified record shows participation in an AI-relevant internship or career opportunity.',
    'AIQIF-C5.4.A2': 'a cohort register gives the total against which participation or progression is measured.',
    'AIQIF-C5.4.O1': 'a completed review compares a verified AI-related career result with a stated target.',
    'AIQIF-C5.4.O2': 'a follow-up evaluates the effect of a change to a career pathway.',
    # C6.1 Computing provision
    'AIQIF-C6.1.F1': 'the relevant learners or researchers have access to computing resources.',
    'AIQIF-C6.1.F2': 'the specifications of those resources support one explicitly stated introductory AI workload.',
    'AIQIF-C6.1.A1': 'usage records show the relevant computing capacity serving a named group of users.',
    'AIQIF-C6.1.A2': 'a support measure addresses a documented failure of capacity or access.',
    'AIQIF-C6.1.O1': 'a completed review compares service performance with a stated capacity or availability target.',
    'AIQIF-C6.1.O2': 'a continuity exercise records how that computing environment performed in recovery.',
    # C6.2 Institutional data readiness
    'AIQIF-C6.2.F1': 'a register lists the relevant institutional datasets or systems.',
    'AIQIF-C6.2.F2': 'a data custodian is assigned to the registered datasets or systems.',
    'AIQIF-C6.2.A1': 'a data-quality check is in operation for a named AI use or for work preparing for one.',
    'AIQIF-C6.2.A2': 'a logged data-quality issue has a recorded outcome.',
    'AIQIF-C6.2.O1': 'a completed review compares data quality with a stated criterion of fitness for use.',
    'AIQIF-C6.2.O2': 'a follow-up measures the effect of a data-quality change on the work that depends on the data.',
    # C6.3 Cybersecurity and resilience
    'AIQIF-C6.3.F1': 'responsibility for the security of the relevant computing environment is assigned to a '
                     'person or office.',
    'AIQIF-C6.3.F2': 'a recovery procedure covers that environment.',
    'AIQIF-C6.3.A1': 'a security test examines a named AI-related threat in the environment assessed.',
    'AIQIF-C6.3.A2': 'an incident or exercise record shows a response action taken.',
    'AIQIF-C6.3.O1': 'a completed security review compares remediation or recovery performance with a stated '
                     'criterion.',
    'AIQIF-C6.3.O2': 'a follow-up test evaluates a change to security controls made in response to a documented '
                     'threat.',
    # C6.4 AI learning environments and accessibility
    'AIQIF-C6.4.F1': 'a learning environment supports one specified introductory AI learning activity.',
    'AIQIF-C6.4.F2': 'learners have a defined route of access to that environment.',
    'AIQIF-C6.4.A1': 'usage records show learners accessing a named AI learning environment.',
    'AIQIF-C6.4.A2': 'a support measure addresses a documented accessibility or capacity issue.',
    'AIQIF-C6.4.O1': 'a completed review compares learner access with a stated service or equity criterion.',
    'AIQIF-C6.4.O2': 'a follow-up evaluates the effect of an improvement to the environment.',
    # C7.1 Research capability
    'AIQIF-C7.1.F1': 'an AI research or applied-inquiry project has a defined objective.',
    'AIQIF-C7.1.F2': 'a responsible lead is assigned to the project.',
    'AIQIF-C7.1.A1': 'an active AI research or applied-inquiry project has a work output that has been reviewed.',
    'AIQIF-C7.1.A2': 'a progress review records a decision on that project.',
    'AIQIF-C7.1.O1': 'a completed review evaluates the quality or application of the project’s output against a '
                     'stated objective.',
    'AIQIF-C7.1.O2': 'a follow-up evaluates the effect of a change to the research agenda or its resources.',
    # C7.2 Innovation and mentoring support
    'AIQIF-C7.2.F1': 'an AI centre, or an innovation function across the institution, has a defined remit.',
    'AIQIF-C7.2.F2': 'a project or mentoring service is available through that function.',
    'AIQIF-C7.2.A1': 'a service record shows an AI project or mentoring engagement undertaken by the function.',
    'AIQIF-C7.2.A2': 'a review of the service records a decision made in response to evidence of its use or delivery.',
    'AIQIF-C7.2.O1': 'a completed review evaluates an output or institutional benefit against the function’s '
                     'objective.',
    'AIQIF-C7.2.O2': 'a follow-up evaluates the effect of a change to the service.',
    # C7.3 Funding, IP and entrepreneurship
    'AIQIF-C7.3.F1': 'a funding, intellectual property or incubation support route is available to eligible '
                     'projects.',
    'AIQIF-C7.3.F2': 'a contact or application route gives access to that support.',
    'AIQIF-C7.3.A1': 'a project record shows use of a funding, intellectual property or incubation support route.',
    'AIQIF-C7.3.A2': 'a review records a funding or translation decision on a named project.',
    'AIQIF-C7.3.O1': 'a completed review evaluates a project’s verified progress against a stated milestone.',
    'AIQIF-C7.3.O2': 'a follow-up evaluates the effect of a change to project support.',
    # C7.4 Collaboration and knowledge transfer
    'AIQIF-C7.4.F1': 'a collaboration work plan specifies substantive AI research or application.',
    'AIQIF-C7.4.F2': 'a partner is assigned responsibility for the planned AI work.',
    'AIQIF-C7.4.A1': 'a delivery record shows substantive AI collaboration beyond a signed agreement.',
    'AIQIF-C7.4.A2': 'feedback from a partner or beneficiary evaluates a named contribution that was delivered.',
    'AIQIF-C7.4.O1': 'a completed review evaluates knowledge transfer, or a result for beneficiaries, against a '
                     'stated objective.',
    'AIQIF-C7.4.O2': 'a follow-up evaluates the effect of a change to the collaboration.',
    # C8.1 Digital services and AI-enabled operations
    'AIQIF-C8.1.F1': 'an institutional digital service has a defined purpose.',
    'AIQIF-C8.1.F2': 'a person or office is assigned responsibility for that service.',
    'AIQIF-C8.1.A1': 'operating records show repeated AI use in a named institutional service.',
    'AIQIF-C8.1.A2': 'a monitoring record evaluates an AI-related exception in the service.',
    'AIQIF-C8.1.O1': 'a completed evaluation compares the service’s benefit with a stated baseline and discloses '
                     'the quality limitations of the comparison.',
    'AIQIF-C8.1.O2': 'a follow-up tests the effect of a change to the workflow or its controls.',
    # C8.2 Industry partnerships
    'AIQIF-C8.2.F1': 'a work plan with industry specifies an AI-related activity.',
    'AIQIF-C8.2.F2': 'the activity defines its contribution to skills, curriculum or projects.',
    'AIQIF-C8.2.A1': 'a delivery record shows an AI-related activity carried out with an industry partner.',
    'AIQIF-C8.2.A2': 'a review evaluates the partner’s delivered contribution to skills, projects or '
                     'opportunities.',
    'AIQIF-C8.2.O1': 'a completed partnership review evaluates a relevant output or outcome against a stated '
                     'objective.',
    'AIQIF-C8.2.O2': 'a follow-up evaluates the effect of a change in delivery agreed jointly with the partner.',
    # C8.3 Entrepreneurship, placement and workforce outcomes
    'AIQIF-C8.3.F1': 'an employment, enterprise or workforce pathway addresses AI skills explicitly.',
    'AIQIF-C8.3.F2': 'an opportunity or referral route connects eligible participants to the pathway.',
    'AIQIF-C8.3.A1': 'a verified record links a participant in the AI pathway to an opportunity or venture.',
    'AIQIF-C8.3.A2': 'a review examines the relationship between participation in the pathway and an observed result.',
    'AIQIF-C8.3.O1': 'a completed review evaluates a verified progression or enterprise result against a stated '
                     'objective.',
    'AIQIF-C8.3.O2': 'a follow-up evaluates the effect of a change to the portfolio of pathways.',
    # C8.4 Measured outcomes
    'AIQIF-C8.4.F1': 'a named AI initiative has an explicit intended outcome.',
    'AIQIF-C8.4.F2': 'a method for measuring that outcome is defined before it is measured.',
    'AIQIF-C8.4.A1': 'recorded results compare the initiative’s outcome with a stated baseline, using a '
                     'disclosed method.',
    'AIQIF-C8.4.A2': 'a review examines an alternative explanation, or a potential harm, that affects how the results '
                     'are interpreted.',
    'AIQIF-C8.4.O1': 'a completed review of the measurements evaluates the benefit within explicitly stated '
                     'limitations.',
    'AIQIF-C8.4.O2': 'a later measurement evaluates the effect of a change to the initiative.',
    # C9.1 Institutional measurement and review
    'AIQIF-C9.1.F1': 'an institutional review process uses defined indicators.',
    'AIQIF-C9.1.F2': 'responsibility for producing that indicator-based review is assigned to a person or office.',
    'AIQIF-C9.1.A1': 'a repeated institutional assessment uses traceable evidence and reproducible calculations.',
    'AIQIF-C9.1.A2': 'a change record distinguishes changes in the institution’s evidence from changes in '
                     'methodology.',
    'AIQIF-C9.1.O1': 'a completed review uses the assessment’s results to evaluate an improvement priority.',
    'AIQIF-C9.1.O2': 'a follow-up evaluates the effect of a revision to the measurement method.',
    # C9.2 Evidence and traceability
    'AIQIF-C9.2.F1': 'an evidence index identifies the source records used for assessment.',
    'AIQIF-C9.2.F2': 'a custodian is assigned to preserve those records.',
    'AIQIF-C9.2.A1': 'a sampled assessment finding can be traced to its requirement and its source passage.',
    'AIQIF-C9.2.A2': 'a corrected item of evidence keeps the earlier record and the reason for the change.',
    'AIQIF-C9.2.O1': 'a completed audit evaluates traceability against an explicit checking procedure.',
    'AIQIF-C9.2.O2': 'a follow-up measures the effect of an improvement to the evidence process.',
    # C9.3 Keeping assessments current
    'AIQIF-C9.3.F1': 'a process monitors relevant changes in accreditation, curriculum or technology.',
    'AIQIF-C9.3.F2': 'a review schedule sets when those changes are considered.',
    'AIQIF-C9.3.A1': 'a change review identifies a requirement affected by an external change.',
    'AIQIF-C9.3.A2': 'a versioned reassessment keeps the earlier result, with an explanation of the change.',
    'AIQIF-C9.3.O1': 'a completed review evaluates how promptly a relevant change was detected.',
    'AIQIF-C9.3.O2': 'a follow-up evaluates the effect of a revision to the monitoring process.',
    # C9.4 Feedback and continuous improvement
    'AIQIF-C9.4.F1': 'a feedback process covers an institutional digital or learning initiative.',
    'AIQIF-C9.4.F2': 'a register of follow-up actions assigns responsibility for the resulting actions.',
    'AIQIF-C9.4.A1': 'a user acceptance or outcome review evaluates a named initiative in operation.',
    'AIQIF-C9.4.A2': 'a corrective action has a recorded check of its completion.',
    'AIQIF-C9.4.O1': 'a completed review evaluates the subsequent result of a change made in response to feedback.',
    'AIQIF-C9.4.O2': 'a later initiative demonstrably applies a lesson from that review.',
}


def build_done_when_v2(rubric_file, out_file):
    """Write done_when_v2.json: each line with the sentence hash of the requirement it rewrites."""
    import json
    from .next_steps import sentence_hash
    rubric = json.loads(open(rubric_file, encoding='utf-8').read())
    conditions = {c['id']: c['text'] for i in rubric['indicators'] for c in i['conditions']}
    assert set(conditions) == set(LINES), sorted(set(conditions) ^ set(LINES))
    out = {'version': 'done-when-2', 'rubric_version': rubric['version'],
           'note': ('One completion line per requirement in the reports’ management register (1 Dec 2026), '
                    'shown after "Complete when". Each asks for exactly what its requirement asks: the same object, '
                    'every qualifier, the same comparison; checked line by line against the requirement and against '
                    'done-when-1. sentence_hash is the first 16 hex digits of the SHA-256 of the requirement sentence: '
                    'when the rubric changes that sentence, the line is not used until it is rewritten and checked.'),
           'conditions': {cid: {'done_when': LINES[cid], 'sentence_hash': sentence_hash(conditions[cid])}
                          for cid in conditions}}
    open(out_file, 'w', encoding='utf-8').write(json.dumps(out, indent=1, ensure_ascii=False) + '\n')
    return out
