export type TripStatus = "planned" | "active" | "done";
export type TripKind = "trip" | "social";
export type VisaStatus =
  | "not_needed"
  | "not_started"
  | "submitted"
  | "approved";

export type ChecklistItem = {
  id: string;
  label: string;
  done: boolean;
};

export type ItineraryItem = {
  id: string;
  day: string;
  title: string;
  note: string;
};

export type Trip = {
  id: string;
  name: string;
  destination: string;
  start_date: string | null;
  end_date: string | null;
  status: TripStatus;
  kind: TripKind;
  travelers: string;
  visa_status: VisaStatus;
  documents: ChecklistItem[];
  itinerary: ItineraryItem[];
  notes: string;
  updated_at: string;
};
