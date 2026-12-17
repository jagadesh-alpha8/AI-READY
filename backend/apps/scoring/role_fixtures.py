"""Test logins by role (workflow audit, 17 Dec 2026, finding 2): starting or cancelling an assessment run or a
background job is InGage staff's; a college answers, adds evidence and finishes its follow-up questions."""
import uuid

from rest_framework.test import APIClient


def operator_client():
    """An InGage consultant's API client, for the steps only staff may take."""
    from apps.accounts.models import User
    name = f'operator-{uuid.uuid4().hex[:8]}'
    client = APIClient()
    client.force_authenticate(User.objects.create_user(username=name, email=f'{name}@ingage.test',
                                                       role=User.Role.CONSULTANT))
    return client


def client_for(test, url, body):
    """The college's client for what a college does, the operator's for a job only staff start."""
    from .capability.publication import college_may_start
    if url.partition('?')[0].rstrip('/').endswith('/transformation-plan'):
        return test.operator
    if url.rstrip('/').endswith('/second-layer/jobs') and isinstance(body, dict) and not college_may_start(
            body.get('operation'), body.get('options')):
        return test.operator
    return test.client
