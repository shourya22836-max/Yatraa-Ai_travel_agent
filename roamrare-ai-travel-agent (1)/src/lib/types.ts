export type TravelStyle = "budget" | "balanced" | "premium";
export type Transport = "Bike" | "Car" | "Flight" | "Bus" | "Train" | "Recommend for me";
export interface Preferences {
  party: string;
  days: number;
  dateMode: "dates" | "month";
  startDate: string;
  endDate: string;
  month: string;
  interests: string[];
  startCity: string;
  destination: string;
  recommend: boolean;
  coordinates?: { lat: number; lng: number };
  transport: Transport;
  budget: number;
  style: TravelStyle;
  travellers: number;
}
export interface Stop { name: string; lat: number; lng: number; activity: string }
export interface Destination {
  id: string;
  name: string;
  region: string;
  tagline: string;
  description: string;
  image: string;
  imageNote: string;
  tags: string[];
  crowd: "Very Peaceful" | "Less Crowded" | "Moderately Crowded";
  crowdNote: string;
  season: string;
  months: number[];
  activities: string[];
  dailyBudget: number;
  dailyPremium: number;
  lat: number;
  lng: number;
  access: string;
  source: string;
  sourceName: string;
  food: string;
  stay: string;
  premiumStay: string;
  caution: string;
  stops: Stop[];
}
export interface TripActivity {
  id: string;
  time: "Morning" | "Afternoon" | "Evening";
  title: string;
  description: string;
  place: string;
  lat: number;
  lng: number;
  distance: number;
  travelMinutes: number;
  timeSlot?: string;
  durationMinutes?: number;
  kind?: "transport" | "stay" | "explore" | "food" | "leisure" | "return";
  costEstimate?: number;
}
export interface TripDay { day: number; title: string; activities: TripActivity[]; estimate: number }
export interface TransportEstimate {
  mode: "Bike" | "Car" | "Bus" | "Train" | "Flight";
  total: number;
  perPerson: number;
  vehicleCount?: number | null;
  fuel: number;
  tolls: number;
  oneWayHours?: number | null;
  summary: string;
  recommended: boolean;
}
export interface BudgetBreakdown {
  accommodation: number;
  food: number;
  experiences: number;
  localTransport: number;
  arrival: number;
  total: number;
  roadDistance: number | null;
  fuel: number;
  tolls: number;
  arrivalIncluded: boolean;
  perPersonDaily?: number;
  perPersonLocal?: number;
  perPersonArrival?: number;
  perPersonTotal?: number;
  localTotal?: number;
  accommodationPerPerson?: number;
  foodPerPerson?: number;
  experiencesPerPerson?: number;
  localTransportPerPerson?: number;
  transportMode?: string;
  recommendedTransport?: string;
  vehicleCount?: number | null;
  oneWayHours?: number | null;
  practicalBudgetPerPerson?: number;
  practicalBudgetTotal?: number;
  bufferAmount?: number;
  scalingNote?: string;
  transportOptions?: TransportEstimate[];
}
export interface Itinerary {
  days: TripDay[];
  budget: BudgetBreakdown;
  note: string;
  mode?: "curated" | "ai-assisted";
  bestSeason?: string;
  seasonFit?: "ideal" | "off-peak" | "flexible";
  seasonNote?: string;
  residencyName?: string;
  residencyNightlyTotal?: number;
  residencyNightlyPerPerson?: number;
  transportSummary?: string;
  practicalBudgetNote?: string;
}
export interface SavedTrip {
  id: string;
  destinationId: string;
  title: string;
  preferences: Preferences;
  itinerary: Itinerary;
  createdAt: string;
}
export const defaultPreferences: Preferences = {
  party: "Couple", days: 4, dateMode: "month", startDate: "", endDate: "", month: "",
  interests: [], startCity: "", destination: "", recommend: true,
  transport: "Recommend for me", budget: 20000, style: "balanced", travellers: 2,
};
