"""Editable original building programs. References guide architectural mood only."""
# Reference, matching biome IDs, palette, construction brief, six building types
DATA = {
"temperate": ("Howl's Moving Castle", "plains sunflower_plains forest flower_forest birch_forest old_growth_birch_forest dark_forest meadow cherry_grove",
"oak_planks bricks copper_block", "Asymmetric gables, copper vents and garden courtyards",
"Clockwork hall|Bakery|Tinker workshop|Herb garden|Gabled cottage|Mill house"),
"taiga": ("Arendelle (Frozen)", "taiga snowy_taiga old_growth_pine_taiga old_growth_spruce_taiga",
"spruce_planks stone_bricks dark_oak_log", "Steep timber roofs and carved ridge beams",
"Timber guildhall|Fish market|Sawmill|Storehouse|Pine lodge|Merchant house"),
"snowy": ("Elsa's Ice Palace (Frozen)", "snowy_plains ice_spikes snowy_slopes frozen_peaks jagged_peaks grove frozen_river frozen_ocean",
"packed_ice blue_ice quartz_block", "Faceted towers and sheltered ice galleries",
"Crystal observatory|Winter bazaar|Glass workshop|Thermal garden|Snow lodge|Ice court house"),
"desert": ("Agrabah (Aladdin)", "desert",
"sandstone smooth_sandstone cyan_terracotta", "Shaded arcades, roof terraces and domes",
"Sun court|Spice souk|Pottery shop|Cistern|Courtyard home|Caravan inn"),
"savanna": ("Zootopia", "savanna savanna_plateau windswept_savanna",
"acacia_planks terracotta glass", "Layered terraces, broad canopies and varied doorway sizes",
"Transit hall|Food arcade|Design studio|Community garden|Terrace flats|Canopy flats"),
"jungle": ("Woodland Elven", "jungle sparse_jungle bamboo_jungle",
"jungle_planks mossy_stone_bricks oak_leaves", "Leaf-shaped roofs and raised wooden galleries",
"Canopy council|Fruit market|Bowyer cottage|Fern nursery|Vine lodge|Tree court"),
"wetlands": ("Laketown (The Hobbit)", "swamp mangrove_swamp river",
"spruce_planks oak_log dark_oak_planks", "Pile foundations and timber boardwalks",
"Council lodge|Fish exchange|Boathouse|Net shed|Stilt home|Fisher lodge"),
"badlands": ("Radiator Springs (Cars)", "badlands wooded_badlands eroded_badlands",
"red_sandstone orange_terracotta iron_block", "Low roadside facades, painted signs and awnings",
"Route museum|Roadside diner|Garage|Water tower|Motel|Ranch house")
}
THEMES = {k:dict(reference=r,biomes=b.split(),palette=p.split(),style=s,types=t.split('|'))
          for k,(r,b,p,s,t) in DATA.items()}

def classify(biome):
    name = biome.removeprefix('minecraft:')
    return next((k for k,t in THEMES.items() if name==k or name in t['biomes']), None)
