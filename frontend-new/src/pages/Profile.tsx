import { useState, type FormEvent, type ReactNode } from 'react';
import { RequireSprint } from '../components/RequireSprint';
import { ActionDialog, Dummy, ErrorState, Loading, Notice, PageHeading, Panel, Pill, Table } from '../components/ui';
import { useAccess } from '../hooks/useAccess';
import { useResource } from '../hooks/useResource';
import { getCollegeProfile } from '../services/assessments';
import { previewApplicability } from '../services/benchmarks';
import { createDepartment, getInstitution, listDepartments, listSystems, updateInstitution } from '../services/institutions';
import type { ApplicabilityPreview, CollegeProfile, Department, InstitutionDetail, InstitutionSystem, Sprint } from '../types/api';
import { departmentFields, departmentPayload } from '../utils/departmentForm';
import { errorMessage } from '../utils/errors';
import { date, humanize } from '../utils/format';

export function Profile() {
  return <RequireSprint>{(sprint) => <ProfileBody key={sprint.institution_id} sprint={sprint} />}</RequireSprint>;
}

function ProfileBody({ sprint }: { sprint: Sprint }) {
  const id = sprint.institution_id;
  const { can, staff } = useAccess();
  const inst = useResource<InstitutionDetail>(() => getInstitution(id), id);
  const depts = useResource<Department[]>(() => listDepartments(id), id);
  const systems = useResource<InstitutionSystem[]>(() => listSystems(id), id);
  const profile = useResource<CollegeProfile>(() => getCollegeProfile(id), id);
  const applicability = useResource<ApplicabilityPreview>(() => previewApplicability(id), id, staff);
  const [editing, setEditing] = useState(false);
  const [addingDepartment, setAddingDepartment] = useState(false);
  const [saved, setSaved] = useState('');
  const addDepartment = can('institution.edit') && (
    <button type="button" className="secondary-button" onClick={() => setAddingDepartment(true)}>Add department</button>
  );

  if (inst.loading) return <Loading label="Loading the institution profile…" />;
  if (inst.error) return <ErrorState error={inst.error} onRetry={() => void inst.refetch()} />;
  const i = inst.data!;
  return (
    <>
      <PageHeading page="profile" actions={can('institution.edit') && !editing && <button className="primary-action" onClick={() => setEditing(true)}>Edit profile</button>} />
      {saved && <Notice tone="success" onClose={() => setSaved('')}>{saved}</Notice>}
      {editing && <EditForm inst={i} onCancel={() => setEditing(false)} onSaved={() => { void inst.refetch(); setEditing(false); setSaved('Institution profile saved.'); }} />}
      {addingDepartment && (
        <ActionDialog title="Add department" fields={departmentFields()} confirmLabel="Add department"
          description="Department counts are separate from the institution totals in Edit profile."
          onClose={() => setAddingDepartment(false)}
          onSubmit={async (values) => {
            await createDepartment(id, departmentPayload(values));
            await Promise.all([inst.refetch(), depts.refetch()]);
            setSaved('Department added.');
          }} />
      )}
      {/* What the profile is for, in one sentence (Institution-1, 4 Dec 2026). */}
      <p className="muted profile-lead">These details describe the institution. They do not change the result, which is read from the documents alone.</p>
      {staff ? <StaffProfile i={i} addDepartment={addDepartment} sprint={sprint} depts={depts.data || []} systems={systems} profile={profile} applicability={applicability.data} /> : (
        // A college sees only what is known, and only what the form can fill (Institution-1, -4, -5); never the
        // team's working notes on the assessment, or the staff-only benchmark profile (Institution-2, -3).
        <div className="feature-grid profile-known">
          <Panel title="The institution" sub="Name, type, affiliation, accreditation and location">
            <Known rows={[
              ['Name', i.name], ['Type', i.institution_type], ['Affiliation', i.university_affiliation],
              ['Accreditation', i.accreditation_details], ['Location', [i.city, i.state].filter(Boolean).join(', ')],
            ]} />
          </Panel>
          <Panel title="Current use of AI" sub="As the institution describes it">
            {i.current_ai_usage ? <p>{i.current_ai_usage}</p>
              : <p className="muted">Not described yet.{can('institution.edit') ? ' Add it with Edit profile.' : ''}</p>}
          </Panel>
          {(addDepartment || i.student_count != null || i.faculty_count != null || i.department_count > 0 || i.program_count > 0 || i.leaders.length > 0) && (
            <Panel title="People and programmes" actions={addDepartment}>
              <Known rows={[
                ['Leaders', i.leaders.map((l) => `${l.name} (${l.role})`).join(', ')],
                ['Students', i.student_count != null ? String(i.student_count) : ''],
                ['Faculty', i.faculty_count != null ? String(i.faculty_count) : ''],
                ['Departments', i.department_count ? String(i.department_count) : ''],
                ['Programmes', i.program_count ? String(i.program_count) : ''],
              ]} />
            </Panel>
          )}
        </div>
      )}
      {staff && applicability.data && applicability.data.benchmarks.length > 0 && (
        <>
          <h2 className="section-title">Applicability with reasons</h2>
          <Table columns={['Benchmark', 'Area', 'Result', 'Reason']}>
            {applicability.data.benchmarks.map((b) => (
              <tr key={b.benchmark_code}><td><strong>{b.benchmark_code}</strong> {b.title}</td><td>{b.pillar_code}</td><td><Pill status={b.result} /></td><td>{b.reason}</td></tr>
            ))}
          </Table>
        </>
      )}
    </>
  );
}

/** One line per known value; nothing for an empty one (Institution-1). */
function Known({ rows }: { rows: [string, string | null | undefined][] }) {
  const known = rows.filter(([, v]) => !!v && String(v).trim());
  if (!known.length) return <p className="muted">Not added yet.</p>;
  return <dl className="kv kv-wide">{known.map(([k, v]) => <div key={k} className="kv-row"><dt>{k}</dt><dd>{v}</dd></div>)}</dl>;
}

/** The staff view of the profile: every card, including the benchmark profile and the assessment's working notes. */
function StaffProfile({ i, addDepartment, sprint, depts, systems, profile, applicability }: {
  i: InstitutionDetail; addDepartment: ReactNode; sprint: Sprint; depts: Department[];
  systems: { loading: boolean; data: InstitutionSystem[] | null };
  profile: { loading: boolean; error: unknown; data: CollegeProfile | null };
  applicability: ApplicabilityPreview | null;
}) {
  const p = profile.data?.profile;
  return (
    <div className="feature-grid">
      <Panel title="Institution identity" sub="Affiliation, accreditation and location">
        <dl className="kv">
          <dt>Name</dt><dd>{i.name}</dd>
          <dt>Type</dt><dd>{i.institution_type || '—'}</dd>
          <dt>Affiliation</dt><dd>{i.university_affiliation || '—'}</dd>
          <dt>Accreditation</dt><dd>{i.accreditation_details || '—'}</dd>
          <dt>Location</dt><dd>{[i.city, i.state, i.country].filter(Boolean).join(', ') || '—'}</dd>
          <dt>Leaders</dt><dd>{i.leaders.length ? i.leaders.map((l) => `${l.name} (${l.role})`).join(', ') : '—'}</dd>
        </dl>
      </Panel>
      <Panel title="Academic portfolio" actions={addDepartment} sub="Programmes, departments, students and faculty">
        <dl className="kv">
          <dt>Students</dt><dd>{i.student_count ?? '—'}</dd>
          <dt>Faculty</dt><dd>{i.faculty_count ?? '—'}</dd>
          <dt>Departments</dt><dd>{i.department_count}</dd>
          <dt>Programmes</dt><dd>{i.program_count}</dd>
        </dl>
        {depts.length > 0 && (
          <ul className="plain-list">{depts.map((d) => <li key={d.id}>{d.name} · {d.program_count} programmes</li>)}</ul>
        )}
      </Panel>
      <Panel title="Regulatory applicability" sub="Benchmark profile used by assessments">
        {profile.loading ? <Loading /> : profile.error ? <ErrorState error={profile.error} /> : !p ? (
          <p className="muted">No benchmark profile is saved yet. Save it under Benchmarks before an assessment cycle.</p>
        ) : (
          <dl className="kv">
            <dt>Institution type</dt><dd>{p.institution_type_name}</dd>
            <dt>Autonomy</dt><dd>{humanize(p.autonomous_status)}</dd>
            <dt>Regulators</dt><dd>{p.approval_bodies.join(', ') || '—'}</dd>
            <dt>Jurisdiction</dt><dd>{p.jurisdiction || '—'}</dd>
            <dt>Programmes</dt><dd>{profile.data!.programmes.length}</dd>
            <dt>Updated</dt><dd>{date(p.updated_at)}</dd>
          </dl>
        )}
      </Panel>
      <Panel title="Technology landscape" sub="Core platforms and data systems">
        {systems.loading ? <Loading /> : !systems.data?.length ? <p className="muted">No systems recorded.</p> : (
          <ul className="plain-list">{systems.data.map((s) => <li key={s.id}>{s.name} {s.tag && <Pill status={s.tag === 'legacy' ? 'at_risk' : 'pending'} label={s.tag_label} />}</li>)}</ul>
        )}
      </Panel>
      <Panel title="Strategic context" sub="Priorities, current AI use, digital maturity">
        <dl className="kv">
          <dt>Priorities</dt><dd>{i.priorities.length ? i.priorities.join(', ') : '—'}</dd>
          <dt>Current AI use</dt><dd>{i.current_ai_usage || '—'}</dd>
          <dt>Digital maturity</dt><dd>{i.digital_maturity_label || '—'}</dd>
        </dl>
        <Dummy code="R-01" title="Investment appetite and constraints" note="No backend fields for budget, procurement or leadership ambition yet.">
          <dl className="kv"><dt>Investment appetite</dt><dd>Medium, staged</dd><dt>Procurement</dt><dd>Annual cycle, April</dd><dt>Ambition</dt><dd>Gold within 12 months</dd></dl>
        </Dummy>
      </Panel>
      <Panel title="Assessment scope" sub="Units, period and benchmark applicability (InGage staff only)">
        <dl className="kv kv-wide">
          <div className="kv-row"><dt>Assessment</dt><dd>{sprint.name || sprint.sprint_code}</dd></div>
          <div className="kv-row"><dt>Academic year</dt><dd>{sprint.academic_year || '—'}</dd></div>
          <div className="kv-row"><dt>Scope</dt><dd>{sprint.description || '—'}</dd></div>
        </dl>
        {applicability && (
          <p className="muted">Applicability: {Object.entries(applicability.counts).map(([k, v]) => `${humanize(k)} ${v}`).join(' · ') || applicability.detail}</p>
        )}
      </Panel>
    </div>
  );
}

function EditForm({ inst, onCancel, onSaved }: { inst: InstitutionDetail; onCancel: () => void; onSaved: () => void }) {
  const [form, setForm] = useState({
    name: inst.name, institution_type: inst.institution_type, affiliation: inst.university_affiliation,
    student_count: String(inst.student_count ?? ''), faculty_count: String(inst.faculty_count ?? ''),
    city: inst.city, state: inst.state, accreditation_details: inst.accreditation_details, current_ai_usage: inst.current_ai_usage,
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const set = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value });
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      await updateInstitution(inst.id, {
        ...form,
        student_count: form.student_count === '' ? null : Number(form.student_count),
        faculty_count: form.faculty_count === '' ? null : Number(form.faculty_count),
      });
      onSaved();
    } catch (err) { setError(errorMessage(err)); } finally { setBusy(false); }
  };
  return (
    <Panel title="Edit institution profile">
      <form className="form-grid" onSubmit={submit}>
        <label className="field span-2"><span>Name *</span><input required value={form.name} onChange={set('name')} /></label>
        <label className="field"><span>Institution type</span><input value={form.institution_type} onChange={set('institution_type')} /></label>
        <label className="field"><span>Affiliation</span><input value={form.affiliation} onChange={set('affiliation')} /></label>
        <label className="field"><span>City</span><input value={form.city} onChange={set('city')} /></label>
        <label className="field"><span>State</span><input value={form.state} onChange={set('state')} /></label>
        <label className="field"><span>Student count</span><input type="number" min={0} max={2147483647} step={1} value={form.student_count} onChange={set('student_count')} /></label>
        <label className="field"><span>Faculty count</span><input type="number" min={0} max={2147483647} step={1} value={form.faculty_count} onChange={set('faculty_count')} /></label>
        <label className="field span-2"><span>Accreditation</span><input value={form.accreditation_details} onChange={set('accreditation_details')} /></label>
        <label className="field span-2"><span>Current AI use</span><textarea rows={2} value={form.current_ai_usage} onChange={set('current_ai_usage')} /></label>
        {error && <div className="span-2"><Notice tone="error">{error}</Notice></div>}
        <div className="button-row span-2">
          <button type="button" className="secondary-button" onClick={onCancel}>Cancel</button>
          <button className="primary-action" disabled={busy}>{busy ? 'Saving…' : 'Save'}</button>
        </div>
      </form>
    </Panel>
  );
}
