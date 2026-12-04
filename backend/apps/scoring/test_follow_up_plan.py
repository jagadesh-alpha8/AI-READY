"""questions-0.2 and the depth reserve (21 Nov 2026), from the test 13 audit
(claude/ai-ready-follow-up-questions-audit.md): every key indicator asked about, questions spread across areas, plain
missing-evidence items in stage order, a share of credit held for depth and earned back by answers."""
from fractions import Fraction

from django.test import SimpleTestCase, TestCase, override_settings

from .capability import depth, reserve
from .capability.engine import documented, release
from .capability.layer2_service import already_counted, better_follow_up

QUOTE = 'The finance committee approved Rs 4 lakh for the AI lab on 12 June 2024, for 300 students in two departments.'


def records(credited, rubric=None):
    rubric = rubric or release()
    out = []
    for indicator in rubric['indicators']:
        for c in indicator['conditions']:
            credit = credited.get(c['id'], 0)
            out.append({'condition_id': c['id'], 'state': 'met' if credit == 1 else 'unknown', 'credit': credit,
                        'parts': [{'id': 'p1', 'credited_as': 'full' if credit else 'not_found',
                                   'citations': [{'source_id': 's1', 'quote': QUOTE}] if credit else []}]})
    return out


class Model:
    """Answers the per-indicator plan; behaviour per test."""

    def __init__(self, reply=None, link_reply=None):
        self.calls, self.reply, self.links, self.link_reply = [], reply, [], link_reply

    def __call__(self, system, content, schema, name):
        import json
        payload = json.loads(content)
        if name == 'depth_question_links':
            self.links.append(payload)
            return self.link_reply(payload) if self.link_reply else {'groups': []}
        self.calls.append(payload)
        if self.reply:
            return self.reply(payload)
        return {'answered': [], 'missing_items': [{'condition_id': r['condition_id'], 'text': 'a simple record of it'}
                                                  for r in payload['requirements_not_yet_shown']],
                'questions': [{'condition_id': r['condition_id'], 'dimension_ids': [d['id'] for d in r['dimensions']],
                               'text': 'How much was spent, who approved it and when? Please share the minutes.'}
                              for r in payload['credited_requirements']]}


class ReserveTests(SimpleTestCase):
    def test_factors(self):
        self.assertEqual(reserve.factor('evidenced', '0.25'), Fraction(3, 4))
        self.assertEqual(reserve.factor('substantiated', '0.25'), Fraction(7, 8))
        self.assertEqual(reserve.factor('strong', '0.25'), 1)
        self.assertEqual(reserve.factor('withdrawn', '0.25'), Fraction(3, 4))   # held for review, not zeroed
        self.assertEqual(reserve.factor('evidenced', '0'), 1)
        self.assertEqual(reserve.factor(None, None), 1)   # runs from before the reserve

    def test_the_headline_holds_the_share_and_answers_earn_it_back(self):
        rubric = release()
        code = rubric['indicators'][0]['code']
        ids = [c['id'] for c in rubric['indicators'][0]['conditions']]
        rows = reserve.stamp(records({ids[0]: 1, ids[1]: Fraction(1, 2)}, rubric), Fraction(1, 4))
        raw = documented({r['condition_id']: r['credit'] for r in rows}, rubric)['overall']
        held = reserve.summary(rows, rubric)
        self.assertEqual(held['evidence_score'], raw)
        self.assertAlmostEqual(held['score'], raw * 0.75, delta=0.011)
        self.assertEqual(held['earned_back_points'], 0)
        self.assertEqual(held['credited_requirements_by_level'], {'evidenced': 2, 'substantiated': 0, 'strong': 0})
        deeper = reserve.stamp([dict(r) for r in rows], Fraction(1, 4), {ids[0]: 'strong', ids[1]: 'withdrawn'})
        after = reserve.summary(deeper, rubric)
        self.assertGreater(after['earned_back_points'], 0)
        self.assertEqual(after['held_for_review'], [ids[1]])
        self.assertEqual({r['condition_id']: r['depth_level'] for r in deeper if r['credit']},
                         {ids[0]: 'strong', ids[1]: 'evidenced'})
        self.assertIn(code, ids[0])

    def test_runs_without_the_reserve_are_unchanged(self):
        rows = records({'AIQIF-C1.1.F1': 1})
        self.assertIsNone(reserve.summary(rows, release()))
        self.assertEqual(reserve.scored_credits(rows)['AIQIF-C1.1.F1'], 1)
        self.assertEqual(reserve.stamp(rows, Fraction(0)), rows)

    def test_follow_up_notes(self):
        row = {'credit': 1, 'depth_share': '1/4', 'depth_level': 'evidenced'}
        self.assertEqual(reserve.follow_up_note(row), 'A quarter of this credit is held until a follow-up answer, with a '
                         'document, shows how widely and how regularly this is done.')
        # Results-6 (walkthrough audit, 4 Dec): nearly in place (5/8 up to below 1, on the ramp) holds a smaller part.
        nearly = {**row, 'credit': 0.75, 'depth_min_credit': '0.625', 'depth_ramp': True}
        self.assertTrue(reserve.follow_up_note(nearly).startswith('A small part of this credit is held'))
        self.assertIsNone(reserve.follow_up_note({**nearly, 'credit': 0.625}))   # at the line nothing is held
        self.assertIn('stays held, because', reserve.follow_up_note(row, closed=True))
        self.assertIn('all of the credit', reserve.follow_up_note({**row, 'depth_level': 'strong'}))
        self.assertIsNone(reserve.follow_up_note({**row, 'credit': 0}))
        self.assertIsNone(reserve.follow_up_note({'credit': 1}))

    @override_settings(DEPTH_CREDIT_MODE='reserve', DEPTH_CREDIT_SHARE='0.25')
    def test_frozen_policy(self):
        policy = reserve.frozen_policy()
        self.assertEqual((policy['mode'], policy['share']), ('reserve', '1/4'))
        self.assertEqual(reserve.run_share({'depth_policy': policy}), Fraction(1, 4))
        self.assertEqual(reserve.run_share({}), 0)

    @override_settings(DEPTH_CREDIT_MODE='', DEPTH_CREDIT_SHARE='0.25')
    def test_switched_off(self):
        self.assertEqual(reserve.frozen_policy()['mode'], 'none')


class PlanTests(SimpleTestCase):
    def setUp(self):
        self.rubric = release()
        # Equal full credit on the first requirement of every key indicator: test 13's tie, everywhere.
        self.firsts = [i['conditions'][0]['id'] for i in self.rubric['indicators']]
        self.rows = reserve.stamp(records({cid: 1 for cid in self.firsts}, self.rubric), Fraction(1, 4))
        # questions-0.4: an owner practice in place has no depth question (two of the firsts are owner practices).
        self.asked = [cid for cid in self.firsts if cid not in depth.OWNER_PRACTICES]

    def plan(self, model=None, **kwargs):
        return depth.plan_all(self.rows, self.rubric, model or Model(), share=Fraction(1, 4), **kwargs)

    def test_every_key_indicator_is_asked_about_and_nothing_is_cut(self):
        questions, notes, shown = self.plan()
        self.assertEqual({q['condition_ids'][0] for q in questions if q['kind'] == 'depth'}, set(self.asked))
        self.assertEqual(len(self.asked), 34)
        self.assertEqual(sum(q['kind'] == 'missing' for q in questions), 36)
        self.assertEqual(len(questions), 70)
        self.assertEqual([q['rank'] for q in questions], list(range(1, 71)))
        self.assertIn('37 model calls', notes[0])   # 36 key indicators and one linking pass

    def test_tied_questions_take_turns_across_areas(self):
        questions, _, _ = self.plan()
        depth_qs = [q for q in questions if q['kind'] == 'depth']
        self.assertEqual(len({q['area'] for q in depth_qs[:9]}), 9)   # nine areas, one each, before any repeats
        points = [q['points_at_stake'] for q in questions]
        self.assertEqual(points, sorted(points, reverse=True))

    def test_points_at_stake(self):
        questions, _, _ = self.plan()
        indicator = self.rubric['indicators'][0]
        depth_q = next(q for q in questions if q['condition_ids'] == [self.firsts[0]])
        self.assertEqual(depth_q['points_at_stake'],
                         float(round(Fraction(1, 4) * Fraction(str(indicator['weight_units'])) / 60, 2)))
        missing_q = next(q for q in questions if q['kind'] == 'missing' and q['indicator'] == indicator['code'])
        self.assertEqual(missing_q['points_at_stake'],
                         float(round(5 * Fraction(3, 4) * Fraction(str(indicator['weight_units'])) / 60, 2)))

    def test_missing_items_are_plain_and_in_stage_order(self):
        questions, _, _ = self.plan()
        level = {c['id']: c['level'] for i in self.rubric['indicators'] for c in i['conditions']}
        for q in questions:
            if q['kind'] == 'missing':
                stages = [level[c] for c in q['condition_ids']]
                self.assertEqual(stages, sorted(stages, key='FAO'.index))
                self.assertRegex(q['text'], r'\n1\. (A simple record of it|Who is responsible for )')   # owners: 0.4
                self.assertNotIn('AIQIF', q['text'])

    def test_a_part_credited_requirement_is_also_a_missing_item(self):
        cid = self.rubric['indicators'][0]['conditions'][2]['id']   # not an owner practice (questions-0.4)
        self.assertNotIn(cid, depth.OWNER_PRACTICES)
        rows = reserve.stamp(records({cid: Fraction(1, 2)}, self.rubric), Fraction(1, 4))
        model = Model()
        questions, _, _ = depth.plan_all(rows, self.rubric, model, share=Fraction(1, 4))
        missing_q = next(q for q in questions if q['kind'] == 'missing' and cid in q['condition_ids'])
        self.assertTrue(any(q['condition_ids'] == [cid] for q in questions if q['kind'] == 'depth'))
        sent = next(p for p in model.calls if p['credited_requirements'])
        self.assertTrue(next(r for r in sent['requirements_not_yet_shown'] if r['condition_id'] == cid)['shown_in_part'])
        self.assertIn(cid, missing_q['condition_ids'])

    def test_what_the_model_gets_wrong_falls_back_to_fixed_wording(self):
        def bad(payload):
            asked = [r for r in payload['credited_requirements'] if r['dimensions']]
            return {'answered': [{'condition_id': r['condition_id'], 'dimension_id': r['dimensions'][0]['id'],
                                  'evidence_quote': 'A quote that is not in the evidence at all.'} for r in asked],
                    'questions': [{'condition_id': r['condition_id'], 'dimension_ids': [r['dimensions'][0]['id']],
                                   'text': 'Under AIQIF-C1.1 rubric, give the score.'} for r in asked],
                    'missing_items': [{'condition_id': r['condition_id'], 'text': 'see rubric'}
                                      for r in payload['requirements_not_yet_shown']]}
        questions, notes, shown = self.plan(Model(bad))
        owners = sorted(set(self.firsts) & depth.OWNER_PRACTICES)
        self.assertEqual(sorted(shown), owners)   # an invented quote answers nothing; owners have nothing to ask
        depth_qs = [q for q in questions if q['kind'] == 'depth']
        self.assertEqual({q['condition_ids'][0] for q in depth_qs}, set(self.asked))
        self.assertTrue(all(q.get('fixed_wording') for q in depth_qs))
        self.assertTrue(all('AIQIF' not in q['text'] for q in questions))
        self.assertTrue(any('fixed wording' in n for n in notes))

    def test_a_malformed_reply_or_the_call_limit_still_asks_everything(self):
        from apps.extraction.exceptions import AIResponseError

        def broken(payload):
            raise AIResponseError('not JSON')
        questions, notes, _ = self.plan(Model(broken))
        self.assertEqual(len(questions), 70)
        self.assertTrue(any('question model failed' in n for n in notes))
        model = Model()
        questions, notes, _ = self.plan(model, max_calls=5)
        self.assertEqual(len(model.calls), 5)
        self.assertEqual(len(questions), 70)
        self.assertTrue(any('past the limit of 5 model calls' in n for n in notes))

    def test_quotes_that_show_every_dimension_need_no_question(self):
        def shown_all(payload):
            return {'answered': [{'condition_id': r['condition_id'], 'dimension_id': d['id'], 'evidence_quote': QUOTE}
                                 for r in payload['credited_requirements'] for d in r['dimensions']],
                    'questions': [], 'missing_items': []}
        questions, _, shown = self.plan(Model(shown_all))
        self.assertEqual(sorted(shown), sorted(self.firsts))
        self.assertFalse([q for q in questions if q['kind'] == 'depth'])

    def test_a_fact_asked_once_is_not_asked_again(self):
        indicator = self.rubric['indicators'][2]   # AI Investment & Resource Planning: F1 and F2 share investment
        f1, f2 = indicator['conditions'][0]['id'], indicator['conditions'][1]['id']
        rows = reserve.stamp(records({f1: 1, f2: 1}, self.rubric), Fraction(1, 4))
        spec = depth.spec()
        shared = set(spec['indicators'][indicator['code']]['conditions'][f1]['dimensions']) & set(
            spec['indicators'][indicator['code']]['conditions'][f2]['dimensions'])
        self.assertTrue(shared)

        def once(declare):
            def reply(payload):
                asked, qs = {}, []
                for r in payload['credited_requirements']:
                    dims = [d['id'] for d in r['dimensions']]
                    for d in [d for d in dims if d in asked]:
                        if declare:
                            asked[d]['also_for'].append(r['condition_id'])
                    new = [d for d in dims if d not in asked]
                    if new:
                        q = {'condition_id': r['condition_id'], 'dimension_ids': new, 'also_for': [],
                             'text': 'How much was spent on the AI lab, and who approved it? Please share the minutes.'}
                        qs.append(q)
                        asked.update({d: q for d in new})
                return {'answered': [], 'questions': qs, 'missing_items': []}
            return reply
        questions, notes, _ = depth.plan_all(rows, self.rubric, Model(once(True)), share=Fraction(1, 4))
        f1_q = next(q for q in questions if q['kind'] == 'depth' and q['condition_ids'][0] == f1)
        self.assertEqual(f1_q['condition_ids'], [f1, f2])   # declared: counts for F2 too
        f2_dims = {d for q in questions if q['condition_ids'][0] == f2 for d in q['dimension_ids']}
        self.assertFalse(f2_dims & shared)   # not asked again for F2, and no fixed-wording repeat
        self.assertFalse([n for n in notes if f2 in n and 'fixed wording' in n and not n.endswith('item.')])
        # Points: each requirement's held credit split over the questions that ask about it.
        worth = Fraction(1, 4) * Fraction(str(indicator['weight_units'])) / 60
        total = sum(Fraction(str(q['points_at_stake'])) for q in questions if q['kind'] == 'depth'
                    and q['indicator'] == indicator['code'])
        self.assertAlmostEqual(float(total), float(2 * worth), delta=0.02)
        # Not declared: the overlap is not assumed; F2 gets its own (fixed-wording) question for the shared fact.
        questions, notes, _ = depth.plan_all(rows, self.rubric, Model(once(False)), share=Fraction(1, 4))
        self.assertEqual(next(q for q in questions if q['kind'] == 'depth' and q['condition_ids'][0] == f1)
                         ['condition_ids'], [f1])
        f2_dims = {d for q in questions if q['condition_ids'][0] == f2 for d in q['dimension_ids']}
        self.assertTrue(shared <= f2_dims)

    def test_what_counts_as_plain(self):
        self.assertTrue(depth._plain_enough('How did student test scores change after the AI tutoring pilot?'))
        self.assertTrue(depth._plain_enough('Which data points does the dashboard track for each department?'))
        for text in ('This would raise your score: please share the minutes.', 'Worth 2.5 points: share the minutes.',
                     'Under the rubric, which body approved the plan?', 'For AIQIF-C1.1, who approved the plan?',
                     'Too short?'):
            self.assertFalse(depth._plain_enough(text), text)

    def test_a_quote_must_say_something(self):
        def dash(payload):
            return {'answered': [{'condition_id': r['condition_id'], 'dimension_id': d['id'], 'evidence_quote': '...'}
                                 for r in payload['credited_requirements'] for d in r['dimensions']],
                    'questions': [], 'missing_items': []}
        _, _, shown = self.plan(Model(dash))
        self.assertEqual(sorted(shown), sorted(set(self.firsts) & depth.OWNER_PRACTICES))   # only nothing-to-ask

    def test_max_questions_cuts_only_when_set(self):
        questions, notes, _ = self.plan(max_questions=10)
        self.assertEqual(len(questions), 10)
        self.assertTrue(any('left out by DEPTH_MAX_QUESTIONS=10' in n for n in notes))


class AnswerHandlingTests(TestCase):
    def test_an_attachment_already_read_is_said_to_be_counted(self):
        attached = [{'id': 'page-1', 'document_id': 'doc-1', 'text': 'The AI policy.'}]
        packet = [{'id': 'page-1', 'document_id': 'doc-1', 'text': 'The AI policy.'}]
        self.assertEqual(already_counted(attached, [], packet), [{'document_id': 'doc-1',
                                                                  'name': 'the document you attached'}])
        self.assertEqual(already_counted(attached, [{'document_id': 'doc-1', 'evidence_role': 'answer_attachment'}],
                                         packet), [])
        self.assertEqual(already_counted(attached, [], []), [])

    def test_a_follow_up_that_repeats_the_question_names_what_is_missing(self):
        asked = 'Which body approved the Strategic Plan, and on what date? Please share the minutes.'
        repeat = 'Which body formally approved the Strategic Plan, on what date, and could you share the minutes?'
        result = {'supported': False, 'dimensions': [{'dimension_id': 'authority', 'support': 'not_supported'}]}
        text = better_follow_up(repeat, asked, result, [], [{'id': 'authority', 'name': 'Authority'}])
        self.assertIn('does not yet show the authority', text)
        self.assertEqual(better_follow_up('Could you also say how many hours it ran?', asked, result, [], []),
                         'Could you also say how many hours it ran?')
        already = [{'document_id': 'd', 'name': 'Criteria 6 (a)'}]
        self.assertTrue(better_follow_up(None, asked, result, already, []).startswith('We had already read Criteria 6 (a)'))
        self.assertIsNone(better_follow_up(None, asked, result, already, [], first=False))


class RescoreTests(SimpleTestCase):
    def test_rescore_keeps_the_held_credit_summary_consistent(self):
        from .management.commands.capability_rescore import rescore
        rubric = release()
        rows = reserve.stamp(records({'AIQIF-C1.1.F1': 1}, rubric), Fraction(1, 4))
        report = {'rubric': rubric, 'assessment': {'records': rows, 'result': {'score': 99, 'documented': {}}}}
        out, _ = rescore(report)
        result = out['assessment']['result']
        self.assertEqual(result['score'], result['depth_reserve']['score'])
        self.assertEqual(result['documented']['overall'], result['score'])
        self.assertGreater(result['depth_reserve']['held_points'], 0)


class FollowUpGainTests(SimpleTestCase):
    def test_the_priority_plan_shows_what_follow_up_answers_can_earn_back(self):
        from .capability import action_plan
        rubric = release()
        first = rubric['indicators'][0]
        ids = [c['id'] for c in first['conditions']]
        rows = reserve.stamp(records({ids[0]: 1, ids[1]: Fraction(1, 2)}, rubric), Fraction(1, 4))
        plan = action_plan.build(rubric, rows)
        held = plan['follow_up']
        worth = Fraction(str(first['weight_units'])) / 60
        self.assertEqual(held['points'], float(round(Fraction(1, 4) * Fraction(3, 2) * worth, 2)))
        self.assertEqual(held['indicators'][0]['indicator'], first['code'])
        self.assertEqual(held['indicators'][0]['requirements'], 2)
        self.assertAlmostEqual(held['points'], reserve.summary(rows, rubric)['held_points'], delta=0.011)
        # Earned back: nothing left to show for a requirement at strong; half the share at substantiated.
        deeper = reserve.stamp([dict(r) for r in rows], Fraction(1, 4), {ids[0]: 'strong', ids[1]: 'substantiated'})
        self.assertEqual(action_plan.build(rubric, deeper)['follow_up']['points'],
                         float(round(Fraction(1, 8) * Fraction(1, 2) * worth, 2)))
        self.assertIsNone(action_plan.build(rubric, records({ids[0]: 1}, rubric))['follow_up'])   # nothing held


class PageRankTests(SimpleTestCase):
    def test_ranks_say_where_a_page_ranked_and_where_the_packet_stopped(self):
        from types import SimpleNamespace
        from .capability.page_use import _ranks
        passages = [SimpleNamespace(source={'id': sid}) for sid in ('a', 'b', 'target', 'c', 'target')]
        diagnostics = {'passages': passages,
                       'requirements': [{'condition_id': 'X.F1', 'fused': [0, 1, 3, 2, 4]},
                                        {'condition_id': 'X.F2', 'fused': [3, 1]}],
                       'packing_attempts': [
                           {'passage': 0, 'condition_id': 'X.F1', 'outcome': 'selected'},
                           {'passage': 1, 'condition_id': 'X.F1', 'outcome': 'selected'},
                           {'passage': 3, 'condition_id': 'X.F1', 'outcome': 'budget_excluded'},
                           {'passage': 2, 'condition_id': 'X.F1', 'outcome': 'budget_excluded'},
                           {'passage': 3, 'condition_id': 'X.F2', 'outcome': 'selected'}]}
        first, second = _ranks(diagnostics, {'target'})
        self.assertEqual((first['best_rank'], first['deepest_rank_taken'], first['target_attempt_outcomes']),
                         (4, 2, ['budget_excluded']))
        self.assertEqual((second['best_rank'], second['deepest_rank_taken']), (None, 1))


class LinkTests(SimpleTestCase):
    """questions-0.3: repeated questions linked so one answer resolves them."""

    def setUp(self):
        self.rubric = release()
        self.firsts = [i['conditions'][0]['id'] for i in self.rubric['indicators']]
        self.rows = reserve.stamp(records({cid: 1 for cid in self.firsts}, self.rubric), Fraction(1, 4),
                                  min_credit=reserve.MIN_CREDIT)

    def plan(self, groups):
        def link(payload):
            ids = [q['id'] for q in payload['questions']]
            return {'groups': [{'question_ids': [ids[a], ids[b]] if isinstance(b, int) else [ids[a]] + [ids[x] for x in b],
                                'text': text} for a, b, text in groups(ids)]}
        return depth.plan_all(self.rows, self.rubric, Model(link_reply=link), share=Fraction(1, 4),
                              min_credit=reserve.MIN_CREDIT)

    def test_a_group_is_asked_once_and_its_members_wait(self):
        text = 'Which body approved your AI strategy and your AI policy, and when? Please share the minutes.'
        questions, notes, _ = self.plan(lambda ids: [(0, 1, text)])
        lead = next(q for q in questions if q.get('linked_ranks'))
        member = next(q for q in questions if q.get('linked_to_rank'))
        self.assertEqual(lead['text'], text)
        self.assertEqual(member['linked_to_rank'], lead['rank'])
        self.assertEqual(lead['linked_ranks'], [member['rank']])
        self.assertEqual(member['rank'], len(questions))   # ranked after everything the college sees
        self.assertTrue(lead['own_text'])
        self.assertTrue(any('1 repeated questions linked into 1' in n for n in notes))
        self.assertIn('69 questions for the college', notes[0])   # two owner practices in place: nothing to ask
        import json
        json.dumps(questions)   # plain data, no references between questions

    def test_bad_groups_are_not_used(self):
        good = 'Which body approved your AI strategy, and when? Please share the minutes.'
        questions, notes, _ = self.plan(lambda ids: [(0, 0, good),                       # one question is no group
                                                     (1, list(range(2, 9)), good),       # more than six
                                                     (10, 11, 'See the rubric, AIQIF-C1.1.'),   # not plain
                                                     (12, 13, good), (13, 14, good)])    # a question in two groups
        linked = [q for q in questions if q.get('linked_to_rank')]
        self.assertEqual(len(linked), 1)   # only 12 + 13
        self.assertEqual(sum('was not used' in n for n in notes), 4)

    def test_without_linking_nothing_changes(self):
        questions, _, _ = depth.plan_all(self.rows, self.rubric, Model(), share=Fraction(1, 4), link=False)
        self.assertFalse([q for q in questions if q.get('linked_to_rank') or q.get('linked_ranks')])


class MinimumCreditTests(SimpleTestCase):
    def test_weak_credit_is_not_asked_about_depth_and_holds_nothing(self):
        from .capability import action_plan
        rubric = release()
        ind = rubric['indicators'][0]
        strong_id, weak_id = ind['conditions'][0]['id'], ind['conditions'][1]['id']
        rows = reserve.stamp(records({strong_id: 1, weak_id: Fraction(1, 4)}, rubric), Fraction(1, 4),
                             min_credit=reserve.MIN_CREDIT)
        by_id = {r['condition_id']: r for r in rows}
        self.assertEqual(reserve.record_factor(by_id[weak_id]), 1)
        self.assertEqual(reserve.record_factor(by_id[strong_id]), Fraction(3, 4))
        self.assertIsNone(reserve.follow_up_note(by_id[weak_id]))
        questions, _, _ = depth.plan_all(rows, rubric, Model(), share=Fraction(1, 4), min_credit=reserve.MIN_CREDIT,
                                         link=False)
        depth_ids = {c for q in questions if q['kind'] == 'depth' for c in q['condition_ids']}
        self.assertEqual(depth_ids, {strong_id})
        missing = next(q for q in questions if q['kind'] == 'missing' and q['indicator'] == ind['code'])
        self.assertIn(weak_id, missing['condition_ids'])   # asked to complete it instead
        held = reserve.summary(rows, rubric)
        self.assertEqual(held['credited_requirements_by_level']['evidenced'], 1)
        self.assertAlmostEqual(action_plan.build(rubric, rows)['follow_up']['points'], held['held_points'], delta=0.011)
        # v1 records (no minimum) keep v1's rule: the weak one holds too.
        v1 = reserve.stamp(records({weak_id: Fraction(1, 4)}, rubric), Fraction(1, 4))
        self.assertEqual(reserve.record_factor(next(r for r in v1 if r['condition_id'] == weak_id)), Fraction(3, 4))


class OwnerQuestionTests(SimpleTestCase):
    """questions-0.4 (Siddharth, 26 Nov): who is responsible is asked only where a practice that requires a named
    person or office is not in place, and nowhere else."""

    def setUp(self):
        self.rubric = release()
        self.ids = {c['id'] for i in self.rubric['indicators'] for c in i['conditions']}

    def plan(self, credited, model=None):
        rows = reserve.stamp(records(credited, self.rubric), Fraction(1, 4))
        model = model or Model()
        questions, notes, _ = depth.plan_all(rows, self.rubric, model, share=Fraction(1, 4), min_credit=Fraction(1, 2),
                                             link=False)
        return questions, notes, model

    def owner_lines(self, questions):
        return [line for q in questions if q['kind'] == 'missing' for line in q['text'].split('\n')
                if line[:1].isdigit() and depth.OWNER_ASK.search(line)]

    def test_the_ten_owner_practices_are_in_the_rubric(self):
        self.assertEqual(len(depth.OWNER_PRACTICES), 10)
        self.assertLessEqual(depth.OWNER_PRACTICES, self.ids)
        self.assertNotIn('AIQIF-C7.4.F2', depth.OWNER_PRACTICES)   # a partner's responsibility, not an owner

    def test_an_owner_practice_not_in_place_is_asked_who_and_nothing_else_is(self):
        everything = {cid: 1 for cid in self.ids}
        partly = dict(everything, **{'AIQIF-C9.2.F2': Fraction(1, 4), 'AIQIF-C2.3.F2': 0})
        questions, _, model = self.plan(partly)
        lines = self.owner_lines(questions)
        self.assertEqual(len(lines), 2)
        self.assertTrue(any('keeping your evidence records' in line for line in lines))
        self.assertTrue(any('each AI service or tool you use' in line for line in lines))
        for q in questions:
            if q['kind'] == 'depth':
                self.assertNotIn('owner', q['dimension_ids'])
                self.assertIsNone(depth.OWNER_ASK.search(q['text']))
        for payload in model.calls:   # the writer never sees the ownership dimension
            for r in payload['credited_requirements']:
                self.assertNotIn('owner', [d['id'] for d in r['dimensions']])
            flagged = {r['condition_id'] for r in payload['requirements_not_yet_shown'] if r.get('ask_who_is_responsible')}
            self.assertLessEqual(flagged, {'AIQIF-C9.2.F2', 'AIQIF-C2.3.F2'})

    def test_owners_in_place_get_no_owner_question(self):
        questions, _, _ = self.plan({cid: 1 for cid in self.ids})
        self.assertEqual(self.owner_lines(questions), [])

    def test_the_writers_owner_questions_elsewhere_are_left_out(self):
        def reply(payload):
            return {'answered': [],
                    'missing_items': [{'condition_id': r['condition_id'],
                                       'text': 'the name of the office responsible for it, with the order'
                                       if r.get('ask_who_is_responsible') else 'who owns this record, by name'}
                                      for r in payload['requirements_not_yet_shown']],
                    'questions': [{'condition_id': r['condition_id'], 'dimension_ids': [d['id'] for d in r['dimensions']],
                                   'also_for': [], 'text': 'Who is responsible for running this programme? Please share the order.'}
                                  for r in payload['credited_requirements']]}
        credited = {cid: 1 for cid in self.ids}
        credited.update({'AIQIF-C9.1.F2': 0, 'AIQIF-C9.1.O1': 0})
        questions, notes, _ = self.plan(credited, Model(reply))
        lines = self.owner_lines(questions)
        self.assertEqual(len(lines), 1)   # the owner practice's own line, the writer's wording kept
        self.assertIn('the office responsible for it', lines[0])
        self.assertTrue(any('asked who is responsible; left out' in n for n in notes))
        self.assertTrue(all(depth.OWNER_ASK.search(q['text']) is None for q in questions if q['kind'] == 'depth'))


class FixedWordingTests(SimpleTestCase):
    """When the writer's wording is not used, a college reads the practice's own stand-alone sentence
    (practice_labels_v1.json), not the rubric's (audit, 26 Nov: "records the disposition of a policy exception")."""

    def test_fixed_wording_uses_the_plain_practice_sentences(self):
        from .capability.presentation import practice_label
        rubric = release()
        rows = reserve.stamp(records({}, rubric), Fraction(1, 4))   # nothing credited: every line falls back
        questions, _, _ = depth.plan_all(rows, rubric, depth._no_model, share=Fraction(1, 4),
                                         min_credit=Fraction(1, 2), link=False)
        conditions = {c['id']: c for i in rubric['indicators'] for c in i['conditions']}
        for q in questions:
            lines = [line for line in q['text'].split('\n') if line[:1].isdigit()]
            for cid, line in zip(q['condition_ids'], lines):
                if cid in depth.OWNER_PRACTICES:
                    continue
                sentence = practice_label(cid)[1].rstrip('.')
                self.assertIn(sentence[1:], line, cid)
                self.assertNotIn(conditions[cid]['text'].rstrip('.')[1:], line, cid)


class TopicNameTests(SimpleTestCase):
    def test_fixed_wording_names_the_topic_as_the_reports_do(self):
        from .capability.depth import topic_title
        from .capability.report_projection import AREA_TITLES
        rubric = release()
        rows = reserve.stamp(records({}, rubric), Fraction(1, 4))
        questions, _, _ = depth.plan_all(rows, rubric, depth._no_model, share=Fraction(1, 4),
                                         min_credit=Fraction(1, 2), link=False)
        names = {i['code']: i['name'] for i in rubric['indicators']}
        for q in questions:
            if q['kind'] != 'missing':
                continue
            code = q['condition_ids'][0].rsplit('.', 1)[0]
            self.assertTrue(q['text'].startswith(f'For {topic_title(code)}, '), q['text'][:80])
            self.assertNotIn(names[code], q['text'].split('\n')[0])
        self.assertEqual(topic_title('AIQIF-C6.3'), 'security and recovery')
        self.assertEqual(topic_title('AIQIF-C1.1'), AREA_TITLES['AIQIF-C1.1'])   # "AI strategy ..." keeps its capitals
