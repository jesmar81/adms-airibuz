import { apiClient } from './client';
import type { Shift, UserShiftAssignment } from '@/types';

export async function getShifts(): Promise<Shift[]> {
  try {
    return await apiClient<Shift[]>('/shifts');
  } catch {
    return [];
  }
}

export async function createShift(data: Omit<Shift, 'id' | 'assigned_employees_count'>): Promise<Shift> {
  return await apiClient<Shift>('/shifts', {
    method: 'POST',
    body: JSON.stringify(data),
  });
}

export async function updateShift(shiftId: string, data: Partial<Shift>): Promise<Shift> {
  return await apiClient<Shift>(`/shifts/${shiftId}`, {
    method: 'PUT',
    body: JSON.stringify(data),
  });
}

export async function deleteShift(shiftId: string): Promise<{ message: string }> {
  return await apiClient<{ message: string }>(`/shifts/${shiftId}`, {
    method: 'DELETE',
  });
}

export async function assignShift(assignment: UserShiftAssignment): Promise<{ success: boolean; message: string }> {
  return await apiClient<{ success: boolean; message: string }>('/shifts/assign', {
    method: 'POST',
    body: JSON.stringify(assignment),
  });
}

export async function getShiftAssignments(): Promise<UserShiftAssignment[]> {
  try {
    return await apiClient<UserShiftAssignment[]>('/shifts/assignments');
  } catch {
    return [];
  }
}
