import type { Destination } from "./types";
import catalog from "../../data/destinations.json";

// Shared, versioned editorial content. All matching and trip calculations run in FastAPI.
export const destinations = catalog as Destination[];
export const findDestination = (id: string) => destinations.find((d) => d.id === id);
export const interestOptions = ["Mountains", "Beaches", "Forests", "Lakes & waterfalls", "Historical places", "Villages", "Adventure", "Surprise me"];
export const money = (value: number) => new Intl.NumberFormat("en-IN", {style:"currency",currency:"INR",maximumFractionDigits:0}).format(value);
