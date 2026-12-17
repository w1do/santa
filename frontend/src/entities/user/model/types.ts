export interface UserLevel {
  number: number;
  name: string;
  badge: string;
  personal_mult: number;
}

export interface UserTotals {
  donated_minor: number;
  gifts_sent: number;
  gifts_received: number;
}

export interface Me {
  id: number | string;
  public_id: string;
  nickname: string;
  avatar_seed: string;
  is_admin: boolean;
  is_blocked: boolean;
  level: UserLevel;
  points: number;
  next_level_points: number;
  tickets: number;
  chance: number;
  totals: UserTotals;
}
