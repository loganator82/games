// To add a game: copy a block, change the words, add a poster (still) and a preview (short loop) to images/.
// link: the game's page, e.g. "bike-race/index.html". Leave it "" and the card says "Coming soon".
// controls: shown on the game's start screen. needsKeyboard: warns phone visitors.
const GAMES = [
  {
    slug: "bike-race",
    title: "Bike Race",
    tagline: "Flip, stomp, dodge saws, and try not to mack.",
    description: "Race a friend on one keyboard. Flip, stomp, dodge saws, and try not to mack.",
    poster: "images/bike-race-poster.webp",
    preview: "images/bike-race.webp",
    accent: "#ff5a47",
    tags: ["1-2 players", "Racing"],
    needsKeyboard: false,
    touch: true,        // on-screen buttons for phones (arcade-play.js)
    controls: [
      { who: "Player 1", keys: "W gas · S brake · A / D lean · tap W twice to jump" },
      { who: "Player 2", keys: "↑ gas · ↓ brake · ← / → lean · tap ↑ twice to jump" },
    ],
    link: "bike-race/index.html",
  },
];
