import type { ReactNode } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { usersApi } from "@/lib/api/users";
import { useUserAdmins } from "../useUsers";

vi.mock("@/lib/api/users", () => ({ usersApi: { list: vi.fn() } }));

it("recorre todas las páginas y excluye clientes", async () => {
  const pages = [
    [{ id: "c1", user_type: { id: "client" } }],
    [{ id: "a1", user_type: { id: "admin" } }],
    [{ id: "sin-tipo", user_type: null }],
  ];
  vi.mocked(usersApi.list).mockImplementation(
    async (params) =>
      ({
        results: pages[(params?.page ?? 1) - 1],
        total_pages: pages.length,
      }) as never
  );
  const client = new QueryClient();
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>{children}</QueryClientProvider>
  );

  const { result } = renderHook(() => useUserAdmins(), { wrapper });

  await waitFor(() => expect(result.current.isSuccess).toBe(true));
  expect(result.current.data?.results.map((u) => u.id)).toEqual([
    "a1",
    "sin-tipo",
  ]);
  expect(usersApi.list).toHaveBeenCalledTimes(3);
});
