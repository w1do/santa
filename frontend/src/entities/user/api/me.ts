import { apiGet, isUnauthorized } from "@/shared/api/client";
import type { Me } from "@/entities/user/model/types";

export async function fetchMe(): Promise<Me | null> {
  try {
    return await apiGet<Me>("/me");
  } catch (error) {
    if (isUnauthorized(error)) {
      return null;
    }

    throw error;
  }
}
