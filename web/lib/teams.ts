// Each team's accent color and logo, by NFLverse code. Colors are from NFLverse's
// teams_colors_logos.csv (a second color, or white, where the first nearly disappears on the dark background).
// Logos are linked from ESPN, not copied into this repository.

// ESPN resizes on request; the full-size files are up to 500 KB each
const logo = (name: string) =>
  `https://a.espncdn.com/combiner/i?img=/i/teamlogos/nfl/500-dark/${name}.png&w=72&h=72`;

export const TEAMS: Record<string, { color: string; logo: string }> = {
  ARI: { color: "#97233F", logo: logo("ari") },
  ATL: { color: "#A71930", logo: logo("atl") },
  BAL: { color: "#9E7C0C", logo: logo("bal") },
  BUF: { color: "#C60C30", logo: logo("buf") },
  CAR: { color: "#0085CA", logo: logo("car") },
  CHI: { color: "#E64100", logo: logo("chi") },
  CIN: { color: "#FB4F14", logo: logo("cin") },
  CLE: { color: "#FF3C00", logo: logo("cle") },
  DAL: { color: "#B0B7BC", logo: logo("dal") },
  DEN: { color: "#FB4F14", logo: logo("den") },
  DET: { color: "#0076B6", logo: logo("det") },
  GB: { color: "#FFB612", logo: logo("gb") },
  HOU: { color: "#A71930", logo: logo("hou") },
  IND: { color: "#A5ACAF", logo: logo("ind") },
  JAX: { color: "#006778", logo: logo("jax") },
  KC: { color: "#E31837", logo: logo("kc") },
  LA: { color: "#FFD100", logo: logo("lar") },
  LAC: { color: "#007BC7", logo: logo("lac") },
  LV: { color: "#A5ACAF", logo: logo("lv") },
  MIA: { color: "#008E97", logo: logo("mia") },
  MIN: { color: "#FFC62F", logo: logo("min") },
  NE: { color: "#C60C30", logo: logo("ne") },
  NO: { color: "#D3BC8D", logo: logo("no") },
  NYG: { color: "#A71930", logo: logo("nyg") },
  NYJ: { color: "#FFFFFF", logo: logo("nyj") },
  PHI: { color: "#A5ACAF", logo: logo("phi") },
  PIT: { color: "#FFB612", logo: logo("pit") },
  SEA: { color: "#69BE28", logo: logo("sea") },
  SF: { color: "#AA0000", logo: logo("sf") },
  TB: { color: "#A71930", logo: logo("tb") },
  TEN: { color: "#4495D2", logo: logo("ten") },
  WAS: { color: "#FFB612", logo: logo("wsh") },
};
