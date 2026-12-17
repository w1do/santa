export const LEVEL_UP_EVENT = "santa:level-up";

export interface LevelUpDetail {
  level: number;
  name?: string;
  global_bonus?: number;
}

export function announceLevelUp(detail: LevelUpDetail) {
  window.dispatchEvent(new CustomEvent<LevelUpDetail>(LEVEL_UP_EVENT, { detail }));
}
