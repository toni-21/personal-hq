export type TripStatus = "planned" | "active" | "done";

export type Trip = {
  id: string;
  name: string;
  destination: string;
  start_date: string | null;
  end_date: string | null;
  status: TripStatus;
  notes: string;
  updated_at: string;
};
