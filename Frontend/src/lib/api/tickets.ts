import { api } from "./client";
import { cleanParams, QueryParams } from "./utils";
import {
  CreateTicketPayload,
  CreateTicketResponse,
  PaginatedResponse,
  ServiceTicket,
  TicketPriority,
  TicketState,
  UpdateTicketPayload,
} from "@/types/api";

const BASE = "/tickets";

export interface TicketListParams {
  page?: number;
  page_size?: number;
  search?: string;
  ordering?: string;
  contact?: string;
  product?: string;
  state?: string;
  priority?: string;
  assigned_user?: string;
  email?: string; // Agregar este campo
}

export interface TicketStatistics {
  total: number;
  by_state: Record<string, number>;
  by_priority: Record<string, number>;
  unassigned: number;
  created_last_7_days: number;
}

export interface AssignTicketPayload {
  assigned_user: string | null;
}

export interface ResolveTicketPayload {
  resolution_notes?: string;
}

export interface ClassifyTicketPayload {
  state: "received" | "diagnosed" | "quoted" | "closed";
}
export interface AttachTicketFileMultipart {
  file: File;
  role?: string;
  detail: string;
}

export interface AttachTicketFileBase64 {
  file_name: string;
  data: string;
  detail: string;
  content_type?: string;
  role?: string;
}

export const ticketsApi = {
  list: (params?: TicketListParams) =>
    api.get<PaginatedResponse<ServiceTicket>>(
      `${BASE}/`,
      cleanParams(params as QueryParams)
    ),
  get: (id: string) => api.get<ServiceTicket>(`${BASE}/${id}/`),
  create: (payload: Partial<CreateTicketPayload>) =>
    api.post<CreateTicketResponse>(`${BASE}/from-package/`, payload),
  update: (id: string, payload: Partial<UpdateTicketPayload>) =>
    api.put<ServiceTicket>(`${BASE}/${id}/`, payload),
  patch: (id: string, payload: Partial<ServiceTicket>) =>
    api.patch<ServiceTicket>(`${BASE}/${id}/`, payload),
  remove: (id: string) => api.delete<void>(`${BASE}/${id}/`),

  listStates: (params?: { search?: string }) =>
    api.get<PaginatedResponse<TicketState>>(
      `${BASE}/states/`,
      cleanParams(params as QueryParams)
    ),
  getState: (id: string) => api.get<TicketState>(`${BASE}/states/${id}/`),
  createState: (payload: Partial<TicketState>) =>
    api.post<TicketState>(`${BASE}/states/`, payload),
  updateState: (id: string, payload: Partial<TicketState>) =>
    api.put<TicketState>(`${BASE}/states/${id}/`, payload),
  patchState: (id: string, payload: Partial<TicketState>) =>
    api.patch<TicketState>(`${BASE}/states/${id}/`, payload),
  removeState: (id: string) => api.delete<void>(`${BASE}/states/${id}/`),

  listPriorities: (params?: { search?: string }) =>
    api.get<PaginatedResponse<TicketPriority>>(
      `${BASE}/priorities/`,
      cleanParams(params as QueryParams)
    ),
  getPriority: (id: string) =>
    api.get<TicketPriority>(`${BASE}/priorities/${id}/`),
  createPriority: (payload: Partial<TicketPriority>) =>
    api.post<TicketPriority>(`${BASE}/priorities/`, payload),
  updatePriority: (id: string, payload: Partial<TicketPriority>) =>
    api.put<TicketPriority>(`${BASE}/priorities/${id}/`, payload),
  patchPriority: (id: string, payload: Partial<TicketPriority>) =>
    api.patch<TicketPriority>(`${BASE}/priorities/${id}/`, payload),
  removePriority: (id: string) => api.delete<void>(`${BASE}/priorities/${id}/`),

  // Acciones
  attachFile: (id: string, payload: FormData | AttachTicketFileBase64) =>
    api.post(`${BASE}/${id}/attach_file/`, payload),
  attachFileMultipart: (id: string, payload: AttachTicketFileMultipart) => {
    const formData = new FormData();
    formData.append("file", payload.file);

    if (payload.role) {
      formData.append("role", payload.role);
    }

    return api.post(`${BASE}/${id}/attach_file/`, formData);
  },

  assign: (id: string, payload: AssignTicketPayload) =>
    api.post<ServiceTicket>(`${BASE}/${id}/assign/`, payload),
  start: (id: string) => api.post<ServiceTicket>(`${BASE}/${id}/start/`),
  diagnose: (id: string) => api.post<ServiceTicket>(`${BASE}/${id}/diagnose/`),
  resolve: (id: string, payload?: ResolveTicketPayload) =>
    api.post<ServiceTicket>(`${BASE}/${id}/resolve/`, payload || {}),
  quote: (id: string, payload?: ResolveTicketPayload) =>
    api.post<ServiceTicket>(`${BASE}/${id}/quote/`, payload || {}),
  close: (id: string) => api.post<ServiceTicket>(`${BASE}/${id}/close/`),
  reopen: (id: string) => api.post<ServiceTicket>(`${BASE}/${id}/reopen/`),
  classify: (id: string, payload: ClassifyTicketPayload) =>
    api.post<ServiceTicket>(`${BASE}/${id}/classify/`, payload),
  setState: (id: string, payload: ClassifyTicketPayload & ResolveTicketPayload) =>
    api.post<ServiceTicket>(`${BASE}/${id}/set-state/`, payload),

  exportExcel: async (params?: TicketListParams) => {
    const result = await api.getBlob(
      `${BASE}/export/`,
      cleanParams(params as QueryParams)
    );
    return result;
  },

  statistics: () => api.get<TicketStatistics>(`${BASE}/statistics/`),
};
