"""Cities where major US interstates meet, used to suggest detours."""

from .domain.geo import Point

HUBS = [
    Point(lat, lng)
    for lat, lng in (
        (35.08, -106.65),  # Albuquerque
        (35.20, -101.83),  # Amarillo
        (33.75, -84.39),  # Atlanta
        (30.45, -91.15),  # Baton Rouge
        (45.78, -108.50),  # Billings
        (33.52, -86.80),  # Birmingham
        (46.81, -100.78),  # Bismarck
        (43.62, -116.21),  # Boise
        (42.89, -78.88),  # Buffalo
        (45.68, -111.04),  # Bozeman
        (42.85, -106.31),  # Casper
        (38.35, -81.63),  # Charleston WV
        (35.23, -80.84),  # Charlotte
        (35.05, -85.31),  # Chattanooga
        (41.14, -104.82),  # Cheyenne
        (41.88, -87.63),  # Chicago
        (39.10, -84.51),  # Cincinnati
        (41.50, -81.69),  # Cleveland
        (34.00, -81.03),  # Columbia SC
        (39.96, -83.00),  # Columbus OH
        (32.78, -96.80),  # Dallas
        (39.74, -104.99),  # Denver
        (41.59, -93.62),  # Des Moines
        (42.33, -83.05),  # Detroit
        (31.76, -106.49),  # El Paso
        (42.13, -80.09),  # Erie
        (46.88, -96.79),  # Fargo
        (35.20, -111.65),  # Flagstaff
        (39.07, -108.55),  # Grand Junction
        (36.07, -79.79),  # Greensboro
        (40.27, -76.88),  # Harrisburg
        (29.76, -95.37),  # Houston
        (39.77, -86.16),  # Indianapolis
        (32.30, -90.18),  # Jackson MS
        (30.33, -81.66),  # Jacksonville
        (39.10, -94.58),  # Kansas City
        (35.96, -83.92),  # Knoxville
        (36.17, -115.14),  # Las Vegas
        (40.81, -96.70),  # Lincoln
        (34.75, -92.29),  # Little Rock
        (38.25, -85.76),  # Louisville
        (33.58, -101.86),  # Lubbock
        (43.07, -89.40),  # Madison
        (35.15, -90.05),  # Memphis
        (44.98, -93.27),  # Minneapolis
        (30.69, -88.04),  # Mobile
        (32.38, -86.30),  # Montgomery
        (36.16, -86.78),  # Nashville
        (29.95, -90.07),  # New Orleans
        (35.47, -97.52),  # Oklahoma City
        (41.26, -95.93),  # Omaha
        (33.45, -112.07),  # Phoenix
        (40.44, -80.00),  # Pittsburgh
        (42.87, -112.45),  # Pocatello
        (45.52, -122.68),  # Portland OR
        (44.08, -103.23),  # Rapid City
        (39.53, -119.81),  # Reno
        (37.54, -77.44),  # Richmond
        (37.27, -79.94),  # Roanoke
        (38.58, -121.49),  # Sacramento
        (38.84, -97.61),  # Salina
        (40.76, -111.89),  # Salt Lake City
        (29.42, -98.49),  # San Antonio
        (32.08, -81.09),  # Savannah
        (41.41, -75.66),  # Scranton
        (32.53, -93.75),  # Shreveport
        (43.55, -96.73),  # Sioux Falls
        (47.66, -117.43),  # Spokane
        (39.78, -89.65),  # Springfield IL
        (37.21, -93.29),  # Springfield MO
        (38.63, -90.20),  # St. Louis
        (43.05, -76.15),  # Syracuse
        (41.65, -83.54),  # Toledo
        (32.22, -110.97),  # Tucson
        (36.15, -95.99),  # Tulsa
        (37.69, -97.34),  # Wichita
        (46.60, -120.51),  # Yakima
    )
]
