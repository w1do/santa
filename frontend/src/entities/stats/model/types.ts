export interface Atmosphere {
  points: number;
  level: number;
  level_name: string;
  global_bonus: number;
  current_threshold: number;
  next_threshold: number;
  progress: number;
}

export interface GameDates {
  donations_start: string;
  deadline: string;
  reveal_at: string;
  draw_at: string;
}

export type GamePhase = "before_start" | "active" | "frozen" | "drawn";

export interface Stats {
  collected_minor: number;
  goal_minor: number;
  min_donation_minor: number;
  donors_count: number;
  gifts_count: number;
  online: number;
  atmosphere: Atmosphere;
  phase: GamePhase;
  dates: GameDates;
  server_time: string;
}
