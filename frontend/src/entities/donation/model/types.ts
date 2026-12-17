export interface DonationGiftRef {
  id: number | string;
  status: string;
}

export interface MyDonation {
  id: number | string;
  amount_minor: number;
  message: string | null;
  points: number;
  created_at: string;
  gift: DonationGiftRef | null;
}

export interface ReceivedGiftDonor {
  nickname: string;
  public_id: string;
}

export interface ReceivedGift {
  id: number | string;
  amount_minor: number;
  message: string | null;
  created_at: string;
  donor: ReceivedGiftDonor | null;
}

export interface DonationsPage {
  items: MyDonation[];
  next_cursor: string | null;
}

export interface GiftsPage {
  items: ReceivedGift[];
  next_cursor: string | null;
}
