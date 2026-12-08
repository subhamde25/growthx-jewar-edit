# Credits and licences: Jewar Airport sample edit

## Talking head and script
Raw footage and script supplied by the recruiter for this test.

## Photos (Wikimedia Commons)
- "Ram Mohan Naidu - Jewar" by Aakash Singh India, CC BY-SA 4.0. Used as the plane card (4.8 to 6.7 s). https://commons.wikimedia.org/wiki/File:Ram_Mohan_Naidu_-_Jewar.jpg
- "Foundation stone NIAL" by Aakash Singh India, CC BY-SA 4.0. Used as the foundation stone card (16.2 to 17.4 s). https://commons.wikimedia.org/wiki/File:Foundation_stone_NIAL.jpg
- "Prime Minister of Bharat, Shri Narendra Damodardas Modi at the inauguration ceremony of the Noida International Airport, Jewar" by the Prime Minister's Office (via PIB), Government Open Data License - India (GODL-India). Used full frame (20.4 to 23.0 s).

- "New Delhi, India" satellite image by the European Space Agency (credit: ESA), via Wikimedia Commons (licence: Attribution). Used as the IGI map insert (12.4 to 14.0 s). https://commons.wikimedia.org/wiki/File:New_Delhi,_India_ESA23519559.jpeg

Both CC BY-SA photos are cropped and zoomed; the crops are shared under the same licence.

## Stock video (Pexels License, free to use)
- 6862465: laptop flight search (0 to 1.1 s)
- 35069807: Delhi traffic, vertical (8.5 to 9.7 s)
- 3695994: boarding an IndiGo plane (24.4 to 26.6 s), plus its own sound; no label on it
- 3701058: crowded departure gate (37.0 to 39.2 s)
- 4919561: empty terminal waiting area (39.2 to 40.0 s), plus its own sound; window band defocused, no label
Source: https://www.pexels.com/video/<id>/

## Stock video (Mixkit Free License)
- 28013: "Departure from an airport", a plane on its take-off roll. Tracked, zoomed, blurred and warm-graded behind the search card (1.1 to 4.8 s). https://mixkit.co/free-stock-video/28013/

## Music and sound effects (Mixkit Free License)
- Music: "Greed" (Mixkit track 404), started 0.24 s in so its drops land on the story turns.
- 51 sound effects from the Mixkit library, each used once, plus three synthesized sounds: the distant jet behind the search card, the power-down on "slower" and the 77,000 counter ticks. The full list with times is in `tools/mix.py` (`SFX`).

## Graphics
Search UI, results list, map, clock, counters, bar chart, operator card and calendar are built in code (`tools/compose.py`). The map uses real coordinates for IGI, Noida and Noida International Airport, with no distances shown. No fares, times or distances were invented: the cab fare digits scramble and never settle.
"Capacity per month ~10 lakh" is the script's 1.2 crore a year divided by 12, and it is footnoted on screen.

The banknotes in the cab fare and cost scenes are generic notes drawn in code (colour, "₹" and the value only). They are not copies of real Indian currency.
The end card folders reuse only the hook's own three questions.

Fonts: Inter / Inter Display (SIL OFL), JetBrains Mono (SIL OFL).
