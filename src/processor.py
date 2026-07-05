import logging
import pandas as pd
from typing import List, Dict, Any, Tuple, Optional

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("TelemetrySpatialProcessor")


class TelemetrySpatialProcessor:
    """
    A utility class to parse raw PUBG match telemetry events, extracting macro-level
    spatial metrics (map names, plane vectors, and safe zone transitions).
    """

    def __init__(self, raw_events: List[Dict[str, Any]], match_id: str):
        """
        Initializes the processor with telemetry events.

        Args:
            raw_events: List of raw telemetry dictionaries.
            match_id: The UUID of the match being processed.
        """
        self.raw_events = raw_events
        self.match_id = match_id
        logger.info(f"Initialized TelemetrySpatialProcessor for Match ID: {self.match_id} with {len(raw_events)} events.")

    def parse_map_name(self) -> str:
        """
        Parses the LogMatchStart event to extract the map name.

        Returns:
            The string name of the map (e.g., 'Erangel_Main', 'Desert_Main'),
            or an empty string if not found.
        """
        logger.info("Parsing match metadata for map name...")
        for event in self.raw_events:
            if event.get("_T") == "LogMatchStart":
                map_name = event.get("mapName", "")
                logger.info(f"Extracted map name: {map_name}")
                return map_name
        logger.warning("LogMatchStart event not found in telemetry.")
        return ""

    def parse_plane_vector(self) -> pd.DataFrame:
        """
        Parses LogPlayerPosition events, filtering for characters in 'Transport' state.
        This isolates player positions while still on the flight path, allowing us
        to chart the plane vector entries.

        Returns:
            A pandas DataFrame with columns:
            ['match_id', 'elapsed_time', 'player_name', 'x', 'y', 'z', 'normalized_x', 'normalized_y']
        """
        logger.info("Extracting plane vector coordinates (LogPlayerPosition in 'Transport' state)...")
        records = []

        for event in self.raw_events:
            if event.get("_T") == "LogPlayerPosition":
                character = event.get("character", {})
                # Look specifically for players in the Transport (plane) state
                if character.get("state") == "Transport":
                    location = character.get("location", {})
                    player_name = character.get("name", "")
                    
                    # Elapsed time or timestamp of the location log
                    elapsed_time = event.get("common", {}).get("isGame", 0.0)
                    
                    x = location.get("x", 0.0)
                    y = location.get("y", 0.0)
                    z = location.get("z", 0.0)

                    # PUBG telemetry uses centimeter scale (0 to 800,000 for 8x8 km maps)
                    # Normalize to 0-1 coordinate range based on standard 8km grid
                    normalized_x = x / 800000.0
                    normalized_y = y / 800000.0

                    records.append({
                        "match_id": self.match_id,
                        "elapsed_time": elapsed_time,
                        "player_name": player_name,
                        "x": x,
                        "y": y,
                        "z": z,
                        "normalized_x": normalized_x,
                        "normalized_y": normalized_y
                    })

        df = pd.DataFrame(records)
        logger.info(f"Extracted {len(df)} plane vector records.")
        return df

    def parse_safe_zones(self, max_elapsed_time: float = 600.0) -> pd.DataFrame:
        """
        Parses LogGameStatePeriodic events to extract the safety zone center
        coordinates and radii for early match phases.

        Args:
            max_elapsed_time: The cutoff in seconds for 'early phase' tracking (default 10 mins).

        Returns:
            A pandas DataFrame with columns:
            ['match_id', 'elapsed_time', 'safety_zone_x', 'safety_zone_y', 'safety_zone_radius',
             'normalized_safety_zone_x', 'normalized_safety_zone_y', 'normalized_safety_zone_radius']
        """
        logger.info(f"Extracting early phase (<={max_elapsed_time}s) safe zone data...")
        records = []

        for event in self.raw_events:
            if event.get("_T") == "LogGameStatePeriodic":
                elapsed_time = event.get("common", {}).get("isGame", 0.0)
                
                # Filter for early game phases based on elapsed time threshold
                if elapsed_time <= max_elapsed_time:
                    game_state = event.get("gameState", {})
                    safety_zone_pos = game_state.get("safetyZonePosition", {})
                    safety_zone_radius = game_state.get("safetyZoneRadius", 0.0)

                    # Ensure we have active circle data
                    if safety_zone_radius > 0:
                        x = safety_zone_pos.get("x", 0.0)
                        y = safety_zone_pos.get("y", 0.0)

                        # Scaling conversion (cm -> normalized 0.0 to 1.0)
                        normalized_x = x / 800000.0
                        normalized_y = y / 800000.0
                        normalized_radius = safety_zone_radius / 800000.0

                        records.append({
                            "match_id": self.match_id,
                            "elapsed_time": elapsed_time,
                            "safety_zone_x": x,
                            "safety_zone_y": y,
                            "safety_zone_radius": safety_zone_radius,
                            "normalized_safety_zone_x": normalized_x,
                            "normalized_safety_zone_y": normalized_y,
                            "normalized_safety_zone_radius": normalized_radius
                        })

        df = pd.DataFrame(records)
        # Drop duplicates since gameStatePeriodic can report multiple identical updates in short intervals
        if not df.empty:
            df = df.drop_duplicates(subset=["elapsed_time", "safety_zone_x", "safety_zone_y", "safety_zone_radius"])
            
        logger.info(f"Extracted {len(df)} unique early phase safe zone records.")
        return df

    def run_spatial_pipeline(self) -> Dict[str, Any]:
        """
        Runs the full extraction pipeline for the match telemetry, packaging the parsed
        metadata, plane vector coordinates, and circle transitions.

        Returns:
            A dictionary containing:
            - 'map_name': str
            - 'plane_vector_df': pd.DataFrame
            - 'safe_zone_df': pd.DataFrame
        """
        logger.info("Executing spatial data processing pipeline...")
        map_name = self.parse_map_name()
        plane_df = self.parse_plane_vector()
        safe_zone_df = self.parse_safe_zones()

        return {
            "match_id": self.match_id,
            "map_name": map_name,
            "plane_vector_df": plane_df,
            "safe_zone_df": safe_zone_df
        }

    def export_to_csv(self, pipeline_output: Dict[str, Any], output_dir: str = ".") -> Tuple[str, str]:
        """
        Exports the isolated spatial DataFrames into clean, lightweight CSV files.

        Args:
            pipeline_output: Dictionary output from `run_spatial_pipeline`.
            output_dir: Target directory path where CSV files will be written.

        Returns:
            A tuple of paths pointing to the generated CSV files.
        """
        import os
        os.makedirs(output_dir, exist_ok=True)
        
        # Prepare file names
        prefix = f"{pipeline_output['match_id']}_{pipeline_output['map_name']}"
        plane_path = os.path.join(output_dir, f"{prefix}_plane_vector.csv")
        safe_zone_path = os.path.join(output_dir, f"{prefix}_safe_zones.csv")

        # Save plane vectors
        plane_df: pd.DataFrame = pipeline_output["plane_vector_df"]
        plane_df.to_csv(plane_path, index=False)
        logger.info(f"Successfully exported plane vector data to: {plane_path}")

        # Save safe zones
        safe_zone_df: pd.DataFrame = pipeline_output["safe_zone_df"]
        safe_zone_df.to_csv(safe_zone_path, index=False)
        logger.info(f"Successfully exported safe zone data to: {safe_zone_path}")

        return plane_path, safe_zone_path
