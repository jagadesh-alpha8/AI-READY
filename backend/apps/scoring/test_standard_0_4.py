"""Assessment standard 0.4 (4 Dec 2026, walkthrough decision Q2): pillar 9 and indicator 8.1's foundations ask for AI.
0.3 stays as it was, and every file keyed by requirement ID reads each run's own wording (capability/alternatives.py)."""
from django.test import SimpleTestCase

from apps.scoring.capability import part_judgment as pj
from apps.scoring.capability import query_profiles as qp
from apps.scoring.capability.engine import DEFAULT_METHODOLOGY, release
from apps.scoring.capability.presentation import practice_label

CHANGED = {f'AIQIF-C9.{i}.{l}{n}' for i in range(1, 5) for l in 'FAO' for n in (1, 2)} | {'AIQIF-C8.1.F1', 'AIQIF-C8.1.F2'}


def texts(rubric):
    return {c['id']: c['text'] for i in rubric['indicators'] for c in i['conditions']}


class StandardFourTests(SimpleTestCase):
    def setUp(self):
        self.r3, self.r4 = release('AIQIF-CAP-0.3'), release('AIQIF-CAP-0.4')

    def test_new_runs_use_0_4_and_only_the_26_sentences_changed(self):
        self.assertEqual(DEFAULT_METHODOLOGY, 'AIQIF-CAP-0.4')
        t3, t4 = texts(self.r3), texts(self.r4)
        self.assertEqual({cid for cid in t3 if t3[cid] != t4[cid]}, CHANGED)
        self.assertTrue(all('AI' in t4[cid] for cid in CHANGED - {'AIQIF-C8.1.F2'}))   # F2 points at F1's service
        for key in ('indicators', 'tiers'):
            self.assertEqual([i.get('weight_units') for i in self.r3[key]], [i.get('weight_units') for i in self.r4[key]])

    def test_each_standard_reads_its_own_parts(self):
        s3, s4 = pj.specification(self.r3), pj.specification(self.r4)
        for cid in CHANGED:
            self.assertEqual(len(s4[cid]['parts']), len(s3[cid]['parts']) + 1, cid)
            added = s4[cid]['parts'][-1]
            if cid.split('.')[-1].startswith('F'):
                self.assertIsNone(added['gate'], cid)   # foundations: general practice is partly in place
            else:
                self.assertTrue(added['gate'] == 'ai' and added['ai_gate'], cid)   # in practice, results: AI only
        unchanged = set(s3) - CHANGED
        self.assertTrue(all(s3[cid] == s4[cid] for cid in unchanged))

    def test_the_credit_rule_gives_what_the_decision_asks(self):
        s4 = pj.specification(self.r4)
        general = lambda spec, last: [{'id': p['id'], 'credited_as': 'full'} for p in spec['parts'][:-1]] + [
            {'id': spec['parts'][-1]['id'], 'credited_as': last}]
        f, a = s4['AIQIF-C9.1.F1'], s4['AIQIF-C9.1.A1']
        self.assertEqual(pj.credit(general(f, 'not_found'), f['parts']), 0.5)    # general QA at foundations: partly
        self.assertEqual(pj.credit(general(f, 'full'), f['parts']), 1.0)         # about AI: in place
        self.assertEqual(pj.credit(general(a, 'not_found'), a['parts']), 0.0)    # general QA in practice: nothing
        self.assertEqual(pj.credit(general(a, 'full'), a['parts']), 1.0)

    def test_retrieval_and_labels_follow_the_wording(self):
        t3, t4 = texts(self.r3), texts(self.r4)
        for cid in CHANGED:
            self.assertNotEqual(qp.evidence_query({'id': cid, 'text': t4[cid]}),
                                qp.evidence_query({'id': cid, 'text': t3[cid]}))
            self.assertIn('AI', practice_label(cid, t4[cid])[1])   # each 0.4 standard sentence stands alone
            self.assertNotEqual(practice_label(cid, t3[cid])[1], practice_label(cid, t4[cid])[1])

    def test_runs_frozen_before_0_4_still_match(self):
        self.assertTrue(pj.parts_hash_matches('4e074968634d7089c391e5d361160dad9396b2470c40fa5f16dccdab34d01099'))
        self.assertTrue(qp.profiles_hash_matches('268385a622adf41ba29447116bcf26fac1ce5fb467b0fc68209e47d4a7b8bde5'))

    def test_the_evidence_map_keeps_its_version(self):
        from apps.evidence_map import spec
        rubric, profiles, parts = spec.rubric_sources()
        self.assertEqual(rubric['version'], 'AIQIF-CAP-0.3')
        self.assertEqual(spec.map_version('one', rubric, profiles, parts), 'em1-ae6dc29f7d4a31840f1fd74931e5cb3251ab8864')
