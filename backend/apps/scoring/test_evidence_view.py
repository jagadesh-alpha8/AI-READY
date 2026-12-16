"""Run evidence for the Assessment Evidence screen (capability/evidence_view.py, 16 Dec 2026): cited documents by their
frozen filename, and requirement text from the run's own rubric. The existing fields stay as they were."""
from django.test import override_settings
from rest_framework.test import APITestCase

from . import test_product_flow as flow
from . import test_publication as pub


@override_settings(**flow.SETTINGS)
class EvidenceViewTests(APITestCase):
    publication_rules = True
    for _name in ('setUp', 'setUp_flow', 'publish', 'model', 'service', 'assess', 'post', 'run_queued', 'document',
                  *[n for n in dir(pub.PublicationTests) if n.startswith('reply_')]):
        locals()[_name] = getattr(pub.PublicationTests, _name)
    del _name

    def evidence(self, run, client=None):
        return (client or self.staff_client).get(f'{self.base}/{run.pk}/evidence')

    def test_documents_and_requirements_come_from_the_frozen_run(self):
        from apps.documents.models import Document
        run = self.assess()
        data = self.evidence(run).data
        self.assertEqual(set(data) >= {'run_id', 'records', 'sources', 'note', 'documents', 'requirements'}, True)
        cited = {s['document_id'] for s in data['sources']}
        self.assertEqual(set(data['documents']), cited)
        frozen = {str(m['document_id']): m['filename'] for m in run.inputs['manifest']}
        for doc_id, info in data['documents'].items():
            self.assertEqual(info['filename'], frozen[doc_id])
            self.assertEqual(info['available'], bool(Document.objects.get(pk=doc_id).file))
            self.assertFalse(info['changed'])
        rubric = {c['id']: c['text'] for i in run.inputs['rubric']['indicators'] for c in i['conditions']}
        for cid, info in data['requirements'].items():
            self.assertEqual(info['text'], rubric[cid])
        self.assertEqual(set(data['requirements']), {r['condition_id'] for r in data['records']})
        self.assertTrue(cited, 'the fixture run cites at least one document')
        if cited:
            # A changed file is flagged; a removed one keeps its frozen name and the excerpts.
            doc = Document.objects.get(pk=next(iter(cited)))
            Document.objects.filter(pk=doc.pk).update(checksum='0' * 64)
            frozen_sum = next(m.get('checksum') for m in run.inputs['manifest'] if str(m['document_id']) == str(doc.pk))
            # Flagged only when the run froze a checksum to compare with (never guessed).
            self.assertEqual(self.evidence(run).data['documents'][str(doc.pk)]['changed'], bool(frozen_sum))
            Document.objects.filter(pk=doc.pk).update(file='')
            after = self.evidence(run).data
            self.assertFalse(after['documents'][str(doc.pk)]['available'])
            self.assertEqual(after['documents'][str(doc.pk)]['filename'], frozen[str(doc.pk)])
            self.assertEqual(after['records'], data['records'])

    def test_an_unpublished_run_stays_closed_to_a_college(self):
        run = self.assess()
        self.assertEqual(self.evidence(run, client=self.client).status_code, 403)
