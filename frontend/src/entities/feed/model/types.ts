export interface FeedDonor {
  nickname: string;
  public_id: string;
  avatar_seed: string;
  level: number;
  badge: string;
}

export interface FeedRecipient {
  nickname: string;
  public_id: string;
  avatar_seed: string;
}

export interface FeedItem {
  id: number | string;
  donor: FeedDonor;
  recipient: FeedRecipient | null;
  amount_minor: number;
  message: string | null;
  created_at: string;
}

export interface FeedPage {
  items: FeedItem[];
  next_cursor: string | null;
}
