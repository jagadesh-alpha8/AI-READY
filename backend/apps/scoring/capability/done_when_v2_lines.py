"""The completion lines, version 2 (1 Dec 2026): one per rubric requirement, in the reports' management register.

Each line completes "Complete when ..." (lower-case start, full stop). Each asks for exactly what its requirement asks:
the same object, every qualifier (named, completed, stated, verified, repeated), the same comparison; nothing weaker,
nothing stricter. build_done_when_v2() writes done_when_v2.json with each requirement's sentence hash.

Every line stands alone (done-when-3, 2 Dec 2026). The rubric writes a dimension's second practice as a sequel to the
first ("an escalation route is defined for those decisions"), and so did these lines; the reports patched them where
they printed alone (presentation._standalone), but the transformation plan, Goals and tasks and the writers' own
inputs got the bare line ("Complete when a defined route exists for escalating those decisions", run 4, 2 Dec). Now
each line names what the other practice set up ("escalating digital or AI decisions"), so it reads the same wherever it
is printed and the writers are never fed a reference they cannot resolve. A reference inside the line's own sentence
("its stated objective") is fine.
"""

LINES = {
    # C1.1 Digital and AI strategy
    'AIQIF-C1.1.F1': 'an approved institutional plan sets out a digital or AI priority.',
    'AIQIF-C1.1.F2': 'a person or office is assigned responsibility for the digital or AI priority in an approved institutional plan.',
    'AIQIF-C1.1.A1': 'delivery records name the part of the institution where an AI initiative is in operation.',
    'AIQIF-C1.1.A2': 'a review of the institution’s portfolio of initiatives records a decision on an AI initiative.',
    'AIQIF-C1.1.O1': 'a completed portfolio review compares a measured result with its stated objective.',
    'AIQIF-C1.1.O2': 'a later record evaluates the effect of a decision taken in a review of the institution’s portfolio of initiatives.',
    # C1.2 Governance and accountability
    'AIQIF-C1.2.F1': 'a committee or other body of the institution holds authority over the relevant digital or AI decisions.',
    'AIQIF-C1.2.F2': 'a defined route exists for escalating digital or AI decisions.',
    'AIQIF-C1.2.A1': 'a dated decision of a governing body concerns an AI use that is in operation.',
    'AIQIF-C1.2.A2': 'an action assigned by a governing body has a recorded follow-up.',
    'AIQIF-C1.2.O1': 'a review evaluates the performance of governance against a named incident or delivery result.',
    'AIQIF-C1.2.O2': 'a follow-up checks that a revised governance rule has been implemented.',
    # C1.3 Investment and resource planning
    'AIQIF-C1.3.F1': 'a commitment of resources supports computing, teaching or innovation capacity relevant to '
                     'digital or AI work.',
    'AIQIF-C1.3.F2': 'a decision allocating resources to digital or AI work names the group or function it is intended to benefit.',
    'AIQIF-C1.3.A1': 'a review compares the resources committed to digital or AI work with a named delivery need.',
    'AIQIF-C1.3.A2': 'a resource decision responds to a documented shortfall in capacity.',
    'AIQIF-C1.3.O1': 'a completed review compares a stated resource cost with a measured benefit or capacity result.',
    'AIQIF-C1.3.O2': 'a follow-up evaluates the effect of a change in resource allocation.',
    # C1.4 Adoption and change
    'AIQIF-C1.4.F1': 'a process is in place for introducing a digital service or teaching tool.',
    'AIQIF-C1.4.F2': 'users of a digital service or teaching tool the institution has introduced have a designated contact for support.',
    'AIQIF-C1.4.A1': 'usage records show repeated use of a digital service or teaching tool within its named deployment scope.',
    'AIQIF-C1.4.A2': 'a support action responds to a documented barrier to adoption.',
    'AIQIF-C1.4.O1': 'a completed review compares adoption with an explicit target.',
    'AIQIF-C1.4.O2': 'a follow-up evaluates a change in adoption or in users’ experience.',
    # C2.1 Responsible AI policy
    'AIQIF-C2.1.F1': 'guidance in force at the institution addresses the use of AI explicitly.',
    'AIQIF-C2.1.F2': 'the institution’s guidance on AI use sets a limit on unsafe or inappropriate use of AI.',
    'AIQIF-C2.1.A1': 'a check at the deployment of an AI tool, or at the onboarding of a user, applies a requirement of the institution’s AI policy.',
    'AIQIF-C2.1.A2': 'a review of sampled AI use records how an exception to the institution’s AI policy was handled.',
    'AIQIF-C2.1.O1': 'a review of the institution’s AI policy evaluates a named incident or assurance finding.',
    'AIQIF-C2.1.O2': 'a follow-up tests the effect of a revised control on responsible AI use.',
    # C2.2 Risk, privacy and security governance
    'AIQIF-C2.2.F1': 'responsibility for the personal or sensitive data the institution holds is assigned to a '
                     'person or office.',
    'AIQIF-C2.2.F2': 'an access-control procedure covers an information system holding personal or sensitive data.',
    'AIQIF-C2.2.A1': 'a risk assessment covers a named AI use that is in operation.',
    'AIQIF-C2.2.A2': 'a recorded risk decision responds to a named change in access or in a supplier.',
    'AIQIF-C2.2.O1': 'a completed risk review compares the level of exposure with a stated risk criterion.',
    'AIQIF-C2.2.O2': 'a follow-up tests whether an implemented remediation is effective.',
    # C2.3 Model, data and lifecycle governance
    'AIQIF-C2.3.F1': 'an inventory lists the AI services in use within the part of the institution assessed.',
    'AIQIF-C2.3.F2': 'each AI service in the institution’s inventory of AI services has a person or office assigned responsibility for it.',
    'AIQIF-C2.3.A1': 'an evaluation record concerns an actual release of, or change to, an AI service.',
    'AIQIF-C2.3.A2': 'a change record states the provenance of the data used by an AI service that was released or changed.',
    'AIQIF-C2.3.O1': 'monitoring after a release compares an AI service’s behaviour in operation with a stated evaluation criterion.',
    'AIQIF-C2.3.O2': 'a rollback or retirement exercise for an AI service records its observed result.',
    # C2.4 Human oversight and assurance
    'AIQIF-C2.4.F1': 'a named AI use with significant consequences for people has a defined route for human '
                     'intervention.',
    'AIQIF-C2.4.F2': 'people affected by an AI use with significant consequences for them have a route for reporting errors or appealing.',
    'AIQIF-C2.4.A1': 'a record shows human oversight of an AI use with significant consequences that is in operation.',
    'AIQIF-C2.4.A2': 'an assurance test examines a specified failure or fairness risk in an AI use with significant consequences for people.',
    'AIQIF-C2.4.O1': 'a reviewer independent of the delivery decision evaluates a named harm or oversight result.',
    'AIQIF-C2.4.O2': 'a follow-up tests the effect of a change to human oversight of an AI use.',
    # C3.1 Curriculum integration
    'AIQIF-C3.1.F1': 'an approved syllabus includes substantive AI or machine-learning content.',
    'AIQIF-C3.1.F2': 'an explicit learning objective covers the AI or machine-learning content of an approved syllabus.',
    'AIQIF-C3.1.A1': 'teaching records show substantive AI content delivered to a named programme group.',
    'AIQIF-C3.1.A2': 'assessed student work shows attainment against an explicit AI learning criterion.',
    'AIQIF-C3.1.O1': 'a completed course review compares AI learning attainment with a stated objective.',
    'AIQIF-C3.1.O2': 'a later assessment evaluates the effect of a curriculum revision.',
    # C3.2 AI literacy across disciplines
    'AIQIF-C3.2.F1': 'an AI literacy learning offer is defined.',
    'AIQIF-C3.2.F2': 'a delivery route makes a defined AI literacy offer available to a named group of learners.',
    'AIQIF-C3.2.A1': 'delivery records show an AI literacy activity for a named discipline.',
    'AIQIF-C3.2.A2': 'a support measure addresses a documented access or learning gap specific to a discipline.',
    'AIQIF-C3.2.O1': 'an assessment reports AI literacy attainment for a named discipline.',
    'AIQIF-C3.2.O2': 'a follow-up assessment evaluates the effect of targeted literacy support.',
    # C3.3 AI-enabled pedagogy and assessment
    'AIQIF-C3.3.F1': 'a course design specifies a learning or feedback activity supported by AI.',
    'AIQIF-C3.3.F2': 'instructions to learners define acceptable use of AI in a learning or feedback activity supported by AI.',
    'AIQIF-C3.3.A1': 'course records show repeated use of a named AI-supported learning activity.',
    'AIQIF-C3.3.A2': 'an assessment check evaluates inappropriate dependence on AI in a learning activity supported by AI.',
    'AIQIF-C3.3.O1': 'a completed evaluation compares learning or feedback results with a stated baseline.',
    'AIQIF-C3.3.O2': 'a follow-up evaluates the effect of a change to the design of a learning activity supported by AI.',
    # C3.4 Applied AI learning
    'AIQIF-C3.4.F1': 'a student project or laboratory route includes substantive AI work.',
    'AIQIF-C3.4.F2': 'a mentoring route is provided for students’ project or laboratory work that includes substantive AI work.',
    'AIQIF-C3.4.A1': 'assessed project work shows an implemented AI application by a named student group.',
    'AIQIF-C3.4.A2': 'a moderation record checks students’ individual contributions to assessed AI project work.',
    'AIQIF-C3.4.O1': 'a completed project review evaluates students’ AI project work against an explicit capability criterion.',
    'AIQIF-C3.4.O2': 'after a change to mentoring or project design for students’ AI project work, later work is evaluated against a comparable criterion.',
    # C4.1 Faculty AI literacy
    'AIQIF-C4.1.F1': 'an AI-focused learning activity for faculty has defined content.',
    'AIQIF-C4.1.F2': 'participation in an AI-focused learning activity is documented for a named faculty group.',
    'AIQIF-C4.1.A1': 'an assessment demonstrates the AI literacy of a named faculty group.',
    'AIQIF-C4.1.A2': 'a support measure addresses a documented gap in faculty AI literacy.',
    'AIQIF-C4.1.O1': 'a completed assessment compares faculty AI literacy with a stated competency criterion.',
    'AIQIF-C4.1.O2': 'a follow-up assessment evaluates the effect of a revision to faculty learning.',
    # C4.2 Role-based faculty capability
    'AIQIF-C4.2.F1': 'an AI learning offer for faculty is directed at a named academic role.',
    'AIQIF-C4.2.F2': 'an AI learning offer for a named academic role includes a practice task that develops a specific AI-related academic skill for the role.',
    'AIQIF-C4.2.A1': 'an assessed task relevant to a named academic role demonstrates a faculty AI skill.',
    'AIQIF-C4.2.A2': 'a support action addresses a documented AI skill gap specific to a named academic role.',
    'AIQIF-C4.2.O1': 'a sample of academic work demonstrates an assessed faculty AI skill in application.',
    'AIQIF-C4.2.O2': 'a later evaluation of tasks tests the effect of a revision to the AI learning pathway for an academic role.',
    # C4.3 AI in academic practice
    'AIQIF-C4.3.F1': 'a record of faculty work shows AI used in an academic task.',
    'AIQIF-C4.3.F2': 'a defined step provides for human review of faculty academic work supported by AI.',
    'AIQIF-C4.3.A1': 'work samples show repeated AI use in a named faculty practice.',
    'AIQIF-C4.3.A2': 'a quality check evaluates faculty academic work supported by AI.',
    'AIQIF-C4.3.O1': 'a completed evaluation compares an academic quality, time or research result with a stated '
                     'baseline.',
    'AIQIF-C4.3.O2': 'a follow-up evaluates a change in practice made in response to a named failure.',
    # C4.4 Staff capability and change enablement
    'AIQIF-C4.4.F1': 'a learning offer on digital tools or workflows is directed at a named non-teaching staff role.',
    'AIQIF-C4.4.F2': 'non-teaching staff applying learning on digital tools or workflows have a defined route to support.',
    'AIQIF-C4.4.A1': 'an assessed task demonstrates a relevant digital or AI skill for a named staff role.',
    'AIQIF-C4.4.A2': 'a support action addresses a documented error in a staff workflow.',
    'AIQIF-C4.4.O1': 'a completed evaluation compares the task performance of staff in a named role with a stated criterion for that role.',
    'AIQIF-C4.4.O2': 'a follow-up evaluates the effect of a change to staff training or support.',
    # C5.1 Student AI literacy
    'AIQIF-C5.1.F1': 'an AI literacy offer is accessible to a named group of students.',
    'AIQIF-C5.1.F2': 'a learning objective defines what an AI literacy offer for students intends them to learn.',
    'AIQIF-C5.1.A1': 'delivery records show AI literacy provision to a named student cohort.',
    'AIQIF-C5.1.A2': 'a support measure addresses a documented gap in participation or attainment.',
    'AIQIF-C5.1.O1': 'an assessment reports students’ AI literacy attainment against an explicit criterion.',
    'AIQIF-C5.1.O2': 'a follow-up evaluates the effect of a change made to close an access or learning gap.',
    # C5.2 Advanced and role-specific skills
    'AIQIF-C5.2.F1': 'an advanced AI or machine-learning skills pathway is defined for a named group of students.',
    'AIQIF-C5.2.F2': 'an advanced AI or machine-learning skills pathway for students includes a practical assessment task.',
    'AIQIF-C5.2.A1': 'student work demonstrates an advanced or role-specific AI skill against an explicit criterion.',
    'AIQIF-C5.2.A2': 'a change in the delivery of an advanced AI skills pathway responds to specific feedback from employers or from the discipline.',
    'AIQIF-C5.2.O1': 'a completed review of an advanced AI skills pathway evaluates a relevant skill or progression result.',
    'AIQIF-C5.2.O2': 'a later evaluation of tasks tests the effect of a revision to an advanced AI skills pathway.',
    # C5.3 Student projects and portfolios
    'AIQIF-C5.3.F1': 'an AI project or portfolio opportunity is available to a named group of students.',
    'AIQIF-C5.3.F2': 'an evaluation criterion addresses students’ individual contributions to an AI project or portfolio.',
    'AIQIF-C5.3.A1': 'a reviewed portfolio identifies the student’s substantive AI contribution.',
    'AIQIF-C5.3.A2': 'a moderation record evaluates a participating student’s project or portfolio.',
    'AIQIF-C5.3.O1': 'a completed evaluation assesses the quality of students’ AI project or portfolio work, or its value to real users, against an explicit criterion.',
    'AIQIF-C5.3.O2': 'a follow-up evaluates the effect of a change to projects or mentoring.',
    # C5.4 Employability and career outcomes
    'AIQIF-C5.4.F1': 'an internship or career opportunity relevant to AI is documented.',
    'AIQIF-C5.4.F2': 'an eligibility rule sets out who can access an AI-relevant internship or career opportunity.',
    'AIQIF-C5.4.A1': 'a verified record shows participation in an AI-relevant internship or career opportunity.',
    'AIQIF-C5.4.A2': 'a cohort register gives the total against which participation or progression is measured.',
    'AIQIF-C5.4.O1': 'a completed review compares a verified AI-related career result with a stated target.',
    'AIQIF-C5.4.O2': 'a follow-up evaluates the effect of a change to a career pathway.',
    # C6.1 Computing provision
    'AIQIF-C6.1.F1': 'the relevant learners or researchers have access to computing resources.',
    'AIQIF-C6.1.F2': 'the specifications of the computing resources available to learners or researchers support one explicitly stated introductory AI workload.',
    'AIQIF-C6.1.A1': 'usage records show the relevant computing capacity serving a named group of users.',
    'AIQIF-C6.1.A2': 'a support measure addresses a documented failure of capacity or access.',
    'AIQIF-C6.1.O1': 'a completed review compares service performance with a stated capacity or availability target.',
    'AIQIF-C6.1.O2': 'a continuity exercise records how the computing environment used for AI work performed in recovery.',
    # C6.2 Institutional data readiness
    'AIQIF-C6.2.F1': 'a register lists the relevant institutional datasets or systems.',
    'AIQIF-C6.2.F2': 'a data custodian is assigned to the datasets or systems in the institution’s data register.',
    'AIQIF-C6.2.A1': 'a data-quality check is in operation for a named AI use or for work preparing for one.',
    'AIQIF-C6.2.A2': 'a logged data-quality issue has a recorded outcome.',
    'AIQIF-C6.2.O1': 'a completed review compares data quality with a stated criterion of fitness for use.',
    'AIQIF-C6.2.O2': 'a follow-up measures the effect of a data-quality change on the work that depends on the data.',
    # C6.3 Cybersecurity and resilience
    'AIQIF-C6.3.F1': 'responsibility for the security of the relevant computing environment is assigned to a '
                     'person or office.',
    'AIQIF-C6.3.F2': 'a recovery procedure covers the computing environment the institution uses for AI work.',
    'AIQIF-C6.3.A1': 'a security test examines a named AI-related threat in the environment assessed.',
    'AIQIF-C6.3.A2': 'an incident or exercise record shows a response action taken.',
    'AIQIF-C6.3.O1': 'a completed security review compares remediation or recovery performance with a stated '
                     'criterion.',
    'AIQIF-C6.3.O2': 'a follow-up test evaluates a change to security controls made in response to a documented '
                     'threat.',
    # C6.4 AI learning environments and accessibility
    'AIQIF-C6.4.F1': 'a learning environment supports one specified introductory AI learning activity.',
    'AIQIF-C6.4.F2': 'learners have a defined route of access to a learning environment for introductory AI learning.',
    'AIQIF-C6.4.A1': 'usage records show learners accessing a named AI learning environment.',
    'AIQIF-C6.4.A2': 'a support measure addresses a documented accessibility or capacity issue.',
    'AIQIF-C6.4.O1': 'a completed review compares learner access with a stated service or equity criterion.',
    'AIQIF-C6.4.O2': 'a follow-up evaluates the effect of an improvement to an AI learning environment.',
    # C7.1 Research capability
    'AIQIF-C7.1.F1': 'an AI research or applied-inquiry project has a defined objective.',
    'AIQIF-C7.1.F2': 'a responsible lead is assigned to an AI research or applied-inquiry project.',
    'AIQIF-C7.1.A1': 'an active AI research or applied-inquiry project has a work output that has been reviewed.',
    'AIQIF-C7.1.A2': 'a progress review records a decision on an active AI research or applied-inquiry project.',
    'AIQIF-C7.1.O1': 'a completed review evaluates the quality or application of an AI project’s output against a stated objective.',
    'AIQIF-C7.1.O2': 'a follow-up evaluates the effect of a change to the institution’s AI research agenda or its resources.',
    # C7.2 Innovation and mentoring support
    'AIQIF-C7.2.F1': 'an AI centre, or an innovation function across the institution, has a defined remit.',
    'AIQIF-C7.2.F2': 'a project or mentoring service is available through an AI centre or institution-wide innovation function.',
    'AIQIF-C7.2.A1': 'a service record shows an AI project or mentoring engagement undertaken by an AI centre or innovation function.',
    'AIQIF-C7.2.A2': 'a review of an AI centre’s or innovation function’s service records a decision made in response to evidence of its use or delivery.',
    'AIQIF-C7.2.O1': 'a completed review evaluates an output or institutional benefit against the objective of an AI centre or innovation function.',
    'AIQIF-C7.2.O2': 'a follow-up evaluates the effect of a change to the service of an AI centre or innovation function.',
    # C7.3 Funding, IP and entrepreneurship
    'AIQIF-C7.3.F1': 'a funding, intellectual property or incubation support route is available to eligible '
                     'projects.',
    'AIQIF-C7.3.F2': 'a contact or application route gives access to funding, intellectual property or incubation support.',
    'AIQIF-C7.3.A1': 'a project record shows use of a funding, intellectual property or incubation support route.',
    'AIQIF-C7.3.A2': 'a review records a funding or translation decision on a named project.',
    'AIQIF-C7.3.O1': 'a completed review evaluates a project’s verified progress against a stated milestone.',
    'AIQIF-C7.3.O2': 'a follow-up evaluates the effect of a change to project support.',
    # C7.4 Collaboration and knowledge transfer
    'AIQIF-C7.4.F1': 'a collaboration work plan specifies substantive AI research or application.',
    'AIQIF-C7.4.F2': 'a partner is assigned responsibility for the AI work planned in a collaboration work plan.',
    'AIQIF-C7.4.A1': 'a delivery record shows substantive AI collaboration beyond a signed agreement.',
    'AIQIF-C7.4.A2': 'feedback from a partner or beneficiary evaluates a named contribution that was delivered.',
    'AIQIF-C7.4.O1': 'a completed review evaluates knowledge transfer, or a result for beneficiaries, against a '
                     'stated objective.',
    'AIQIF-C7.4.O2': 'a follow-up evaluates the effect of a change to an AI research or application collaboration.',
    # C8.1 Digital services and AI-enabled operations
    'AIQIF-C8.1.F1': 'an institutional digital service has a defined purpose.',
    'AIQIF-C8.1.F2': 'a person or office is assigned responsibility for an institutional digital service with a defined purpose.',
    'AIQIF-C8.1.A1': 'operating records show repeated AI use in a named institutional service.',
    'AIQIF-C8.1.A2': 'a monitoring record evaluates an AI-related exception in an institutional service that uses AI.',
    'AIQIF-C8.1.O1': 'a completed evaluation compares an AI-supported service’s benefit with a stated baseline and discloses the quality limitations of the comparison.',
    'AIQIF-C8.1.O2': 'a follow-up tests the effect of a change to a workflow that uses AI, or to its controls.',
    # C8.2 Industry partnerships
    'AIQIF-C8.2.F1': 'a work plan with industry specifies an AI-related activity.',
    'AIQIF-C8.2.F2': 'an AI-related activity planned with industry defines its contribution to skills, curriculum or projects.',
    'AIQIF-C8.2.A1': 'a delivery record shows an AI-related activity carried out with an industry partner.',
    'AIQIF-C8.2.A2': 'a review evaluates an industry partner’s delivered contribution to skills, projects or opportunities.',
    'AIQIF-C8.2.O1': 'a completed partnership review evaluates a relevant output or outcome against a stated '
                     'objective.',
    'AIQIF-C8.2.O2': 'a follow-up evaluates the effect of a change in delivery agreed jointly with an industry partner.',
    # C8.3 Entrepreneurship, placement and workforce outcomes
    'AIQIF-C8.3.F1': 'an employment, enterprise or workforce pathway addresses AI skills explicitly.',
    'AIQIF-C8.3.F2': 'an opportunity or referral route connects eligible participants to an employment, enterprise or workforce pathway in AI skills.',
    'AIQIF-C8.3.A1': 'a verified record links a participant in an AI pathway to an opportunity or venture.',
    'AIQIF-C8.3.A2': 'a review examines the relationship between participation in an AI pathway and an observed result.',
    'AIQIF-C8.3.O1': 'a completed review evaluates a verified progression or enterprise result against a stated '
                     'objective.',
    'AIQIF-C8.3.O2': 'a follow-up evaluates the effect of a change to the institution’s portfolio of AI pathways.',
    # C8.4 Measured outcomes
    'AIQIF-C8.4.F1': 'a named AI initiative has an explicit intended outcome.',
    'AIQIF-C8.4.F2': 'a method for measuring the intended outcome of a named AI initiative is defined before it is measured.',
    'AIQIF-C8.4.A1': 'recorded results compare an AI initiative’s outcome with a stated baseline, using a disclosed method.',
    'AIQIF-C8.4.A2': 'a review examines an alternative explanation, or a potential harm, that affects how an AI initiative’s results are interpreted.',
    'AIQIF-C8.4.O1': 'a completed review of an AI initiative’s measured results evaluates its benefit within explicitly stated limitations.',
    'AIQIF-C8.4.O2': 'a later measurement evaluates the effect of a change to an AI initiative.',
    # C9.1 Institutional measurement and review
    'AIQIF-C9.1.F1': 'an institutional review process uses defined indicators.',
    'AIQIF-C9.1.F2': 'responsibility for producing the institution’s indicator-based review is assigned to a person or office.',
    'AIQIF-C9.1.A1': 'a repeated institutional assessment uses traceable evidence and reproducible calculations.',
    'AIQIF-C9.1.A2': 'a change record distinguishes changes in the institution’s evidence from changes in '
                     'methodology.',
    'AIQIF-C9.1.O1': 'a completed review uses the results of the institution’s own assessment to evaluate an improvement priority.',
    'AIQIF-C9.1.O2': 'a follow-up evaluates the effect of a revision to the institution’s method of assessment.',
    # C9.2 Evidence and traceability
    'AIQIF-C9.2.F1': 'an evidence index identifies the source records used for assessment.',
    'AIQIF-C9.2.F2': 'a custodian is assigned to preserve the source records listed in the institution’s evidence index.',
    'AIQIF-C9.2.A1': 'a sampled assessment finding can be traced to its requirement and its source passage.',
    'AIQIF-C9.2.A2': 'a corrected item of evidence keeps the earlier record and the reason for the change.',
    'AIQIF-C9.2.O1': 'a completed audit evaluates traceability against an explicit checking procedure.',
    'AIQIF-C9.2.O2': 'a follow-up measures the effect of an improvement to the institution’s evidence process.',
    # C9.3 Keeping assessments current
    'AIQIF-C9.3.F1': 'a process monitors relevant changes in accreditation, curriculum or technology.',
    'AIQIF-C9.3.F2': 'a review schedule sets when changes in accreditation, curriculum or technology are considered.',
    'AIQIF-C9.3.A1': 'a change review identifies a requirement affected by an external change.',
    'AIQIF-C9.3.A2': 'a versioned reassessment keeps the earlier result, with an explanation of the change.',
    'AIQIF-C9.3.O1': 'a completed review evaluates how promptly a relevant change was detected.',
    'AIQIF-C9.3.O2': 'a follow-up evaluates the effect of a revision to the process for monitoring external changes.',
    # C9.4 Feedback and continuous improvement
    'AIQIF-C9.4.F1': 'a feedback process covers an institutional digital or learning initiative.',
    'AIQIF-C9.4.F2': 'a register of follow-up actions assigns responsibility for the actions arising from feedback on an initiative.',
    'AIQIF-C9.4.A1': 'a user acceptance or outcome review evaluates a named initiative in operation.',
    'AIQIF-C9.4.A2': 'a corrective action has a recorded check of its completion.',
    'AIQIF-C9.4.O1': 'a completed review evaluates the subsequent result of a change made in response to feedback.',
    'AIQIF-C9.4.O2': 'a later initiative demonstrably applies a lesson from a review of an earlier change.',
}


def build_done_when_v2(rubric_file, out_file):
    """Write done_when_v2.json: each line with the sentence hash of the requirement it rewrites."""
    import json
    from .next_steps import sentence_hash
    rubric = json.loads(open(rubric_file, encoding='utf-8').read())
    conditions = {c['id']: c['text'] for i in rubric['indicators'] for c in i['conditions']}
    assert set(conditions) == set(LINES), sorted(set(conditions) ^ set(LINES))
    out = {'version': 'done-when-3', 'rubric_version': rubric['version'],
           'note': ('One completion line per requirement in the reports’ management register (1 Dec 2026), '
                    'shown after "Complete when"; each stands alone, naming its object (2 Dec 2026). Each asks for '
                    'exactly what its requirement asks: the same object, every qualifier, the same comparison; '
                    'checked line by line against the requirement and against done-when-1. sentence_hash is the '
                    'first 16 hex digits of the SHA-256 of the requirement sentence: when the rubric changes that '
                    'sentence, the line is not used until it is rewritten and checked.'),
           'conditions': {cid: {'done_when': LINES[cid], 'sentence_hash': sentence_hash(conditions[cid])}
                          for cid in conditions}}
    open(out_file, 'w', encoding='utf-8').write(json.dumps(out, indent=1, ensure_ascii=False) + '\n')
    return out
