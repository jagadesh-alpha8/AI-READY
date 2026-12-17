import type { DialogField } from '../components/ui';
import type { Department } from '../types/api';
import type { DepartmentPayload } from '../types/workflow';

export function departmentFields(item?: Department): DialogField[] {
  return [
    { name: 'name', label: 'Department', required: true, initial: item?.name || '' },
    { name: 'head_name', label: 'Head', initial: item?.head_name || '' },
    { name: 'faculty_count', label: 'Faculty', type: 'number', initial: String(item?.faculty_count ?? '') },
    { name: 'student_count', label: 'Students', type: 'number', initial: String(item?.student_count ?? '') },
    { name: 'program_count', label: 'Programmes', type: 'number', initial: String(item?.program_count ?? '') },
  ];
}

export function departmentPayload(v: Record<string, string>): DepartmentPayload {
  const count = (value: string) => value === '' ? undefined : Number(value);
  return {
    name: v.name, head_name: v.head_name,
    faculty_count: count(v.faculty_count), student_count: count(v.student_count), program_count: count(v.program_count),
  };
}
