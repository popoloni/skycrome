"""Text and screenshot keys for the 53 lessons in the English guide."""

chapters = {
    3: "Start here",
    11: "Read the field",
    16: "Inspect the image",
    19: "Light and colour",
    27: "Stars and noise",
    32: "Detail and curves",
    38: "Five worked examples",
    48: "Save and export",
    53: "Checks and recovery",
}


# Each entry gives the page, title, image key, introduction, three steps,
# bottom note and label. Keep the entries in reading order.
pages = [
    (
        3, 'Install or update Skycrome', 'demo',
        (
            'Keep the whole project together. The mobile editor opens a local web page and uses '
            'the same processing engine as the classic interface.'
        ),
        [
            (
                'Unpack the iOS release',
                (
                    'Stop the previous script. Extract Skycrome_3_1_3_iOS.zip. Copy the entire '
                    'Skycrome_3_1_3 folder into Pythonista 3. Keep cielo, cataloghi and mobile-app '
                    'together.'
                ),
            ),
            (
                'Launch the editor',
                (
                    'In Pythonista, open mobile-app/main.py and press Run. Wait for the Monkey '
                    'Head Nebula to appear. The Esempio badge identifies the included example. You '
                    'can practise on it and export the result.'
                ),
            ),
            (
                'Keep the classic interface',
                (
                    'Close the mobile view before running Skycrome_v2_5_0.py in the top folder. '
                    'The two interfaces share the archive and presets. Run one at a time so their '
                    'log entries stay separate.'
                ),
            ),
        ],
        (
            'The editor opens in English or Italian. Choose the three-dot menu → Language (Lingua) '
            'to switch. The screenshots use Italian. Skycrome 3.1.3 reports engine 2.5.0.'
        ),
        'FIRST LAUNCH',
    ),
    (
        4, 'Make your first edit', 'gamma_confirmed',
        (
            'Try the included nebula first. The names in brackets help you find the same controls '
            'in the English interface.'
        ),
        [
            (
                'Find the midtones',
                (
                    'Choose Luce (Light) and Toni (Tones). Leave Nero at 0 and Bianco at 255. Look '
                    'at the dark notch on the right edge of the nebula and the faint cloud above '
                    'it.'
                ),
            ),
            (
                'Raise Gamma to 1.12',
                (
                    'Drag Gamma to the right, or tap its value and enter 1.12. Confirm with OK. '
                    'The display reads 1,12. This lifts the middle tones while keeping the black '
                    'and white settings in place.'
                ),
            ),
            (
                'Compare and save',
                (
                    'Wait for Sviluppo completato. Tap the split rectangle beside the object name '
                    'and drag the divider. In Pythonista, tap Esporta → Salva in File to save '
                    'directly. Page 50 explains the options.'
                ),
            ),
        ],
        (
            'Anteprima rapida shows a reduced simulation. After you release the slider, the app '
            'groups changes for 220 ms, then renders from the working source. You can keep '
            'editing. The latest settings take priority.'
        ),
        'PREVIEW AND FINAL RESULT',
    ),
    (
        5, 'Open a file or a photo', 'open',
        (
            'Tap Apri (Open) at the top. Save the current result or its settings first. Opening a '
            'different image starts a new edit history.'
        ),
        [
            (
                'Use File for original data',
                (
                    'Choose File for a TIFF or FITS stack. For 16-bit TIFF, use uncompressed RGB or '
                    'greyscale with strips and no alpha channel. FITS needs an uncompressed primary '
                    'image with one or three planes, up to 12.5 megapixels per plane.'
                ),
            ),
            (
                'Use Foto for your library',
                (
                    'Tap Foto and choose one still image. Photos may supply a converted copy. If '
                    'the picker closes without a selection, try again or close Apri with the '
                    'upper-right ×.'
                ),
            ),
            (
                'Check the handoff',
                (
                    'Tap the object name above the viewer. Check the detected format, bit depth and '
                    'working size. If they differ from what you expected, reopen the source using '
                    'File. See page 54 if a picker stalls.'
                ),
            ),
        ],
        (
            'File also accepts JPEG and PNG. WebP and HEIF support depends on the installed '
            'decoders. In Apri, choose Esempio incluso to return to the practice image or Archivio '
            'to retrieve an export.'
        ),
        'MORE SOURCES',
    ),
    (
        6, 'Choose the preview size', 'size',
        (
            'The working preview controls the size of the image you edit. A large 16-bit TIFF can '
            'still produce a PNG at its original dimensions. Zoom only changes what you see.'
        ),
        [
            (
                'Pick a long edge',
                (
                    'In Apri, find Lato massimo dell’anteprima di lavoro. Select 2048 px to see '
                    'finer detail or 1280 px to use less memory. Choose before opening the image.'
                ),
            ),
            (
                'Check the source',
                (
                    'Use File to open the original stack. The information panel shows the working '
                    'size. For JPEG, FITS and other inputs without a separate TIFF option, the '
                    'final PNG uses that size.'
                ),
            ),
            (
                'Choose the export size',
                (
                    'In Esporta, keep Risoluzione del TIFF originale checked for full detail. '
                    'Clear it for a smaller file. The dimensions beside PNG finale change as you '
                    'switch. See page 50.'
                ),
            ),
        ],
        (
            'A 3443 × 7226 TIFF gives a 976 × 2048 working preview. The full export reads the '
            'original in strips. The sample TIFF on GitHub already measures 976 × 2048, so it '
            'cannot produce the larger file.'
        ),
        'TRY IT WITH THE ORION MOSAIC',
    ),
    (
        7, 'Enter an exact value', 'gamma_entry',
        (
            'Tap the number at the end of a slider. The row changes into an entry box that shows '
            'the permitted range for that setting.'
        ),
        [
            (
                'Read the limits',
                (
                    'The Gamma field accepts 0.50 to 2.00 in steps of 0.01. A comma or a period '
                    'works as the decimal separator. Use the ± button, where shown, to reverse the '
                    'sign.'
                ),
            ),
            (
                'Confirm or discard',
                (
                    'Tap OK or press Enter to apply the number. If the field stays open, check the '
                    'limits and step shown above it. Use × or Escape to leave the previous value '
                    'unchanged.'
                ),
            ),
            (
                'Reset one control',
                (
                    'The circular arrow inside the entry row restores this one value. The larger '
                    'reset arrow beside the history controls restores the entire current profile or '
                    'module.'
                ),
            ),
        ],
        (
            'Some limits move as you edit. Nero must stay below Bianco. Each curve output must stay '
            'between its neighbours. Use the range shown for the active row if a number is refused.'
        ),
        'WHEN A VALUE WILL NOT SAVE',
    ),
    (
        8, 'Undo, redo or start over', 'undo',
        (
            'The two bent arrows move through this photo’s edits. The circular arrow resets its '
            'settings. Each has a different scope.'
        ),
        [
            (
                'Step back once',
                (
                    'On the example, set Gamma to 1.12, then Contrasto to 9. Tap the left arrow '
                    'once. Gamma stays at 1.12 and Contrasto returns to 0, as shown here.'
                ),
            ),
            (
                'Step forward again',
                (
                    'Tap the right arrow to restore 9. Making a fresh change after Undo clears the '
                    'forward history. Skycrome keeps up to 45 undo steps for the open photo.'
                ),
            ),
            (
                'Choose the right reset',
                (
                    'Tap the circular arrow to restore the active profile or module. Use the wand '
                    'and Usa suggerimento automatico to return to the suggested full profile. Tap '
                    'Apri to choose a different source.'
                ),
            ),
        ],
        (
            'Undo also works after a profile change. History belongs to the current photo. Save the '
            'recipe as a preset if you want to use it after changing images or restarting the app.'
        ),
        'CHECKED IN THE APP',
    ),
    (
        9, 'Work on a wider screen', 'tablet',
        (
            'On a wide display the controls sit to the right of the photo. The histogram and '
            'information strip appear when there is enough room.'
        ),
        [
            (
                'Start the local browser',
                (
                    'Install Python 3.10 or later with NumPy and Pillow. In the project folder, run '
                    'python3 mobile-app/main.py in a terminal. If the browser stays closed, open '
                    'the local address printed there.'
                ),
            ),
            (
                'Read the side panel',
                (
                    'The tabs and controls match the phone layout. Use the plus and minus buttons '
                    'to zoom. The strip below the viewer gives the source, dimensions and image '
                    'scale when available.'
                ),
            ),
            (
                'Read the RGB graph',
                (
                    'Istogramma samples the last confirmed view. Shadows are on the left and '
                    'highlights on the right. Each channel has its own logarithmic height scale. '
                    'Use it to spot crowding at the ends.'
                ),
            ),
        ],
        (
            'Keep the Python process running. Opening index.html alone cannot start the engine. You '
            'can drop a file on the browser page and download exported products from their links.'
        ),
        'BROWSER SESSION',
    ),
    (
        10, 'Switch language or use night mode', 'language',
        (
            'Open the three-dot menu. You can switch languages while you edit. Night mode changes '
            'the display and keeps your saved colours intact.'
        ),
        [
            (
                'Match the screenshots',
                (
                    'Choose Language or Lingua, then Italiano to follow these screens or English '
                    'to use the translated controls. Your settings stay in place and the app '
                    'remembers the language.'
                ),
            ),
            (
                'Protect your night vision',
                (
                    'Tap Modalità notte (Night mode) to turn the display red. Choose Disattiva '
                    'modalità notte before judging star colours, halos or the sky background.'
                ),
            ),
            (
                'Find help and diagnostics',
                (
                    'Tap Guida rapida or the Skycrome name for a short guide. Torna alla foto '
                    'takes you back. The same menu opens Archivio (Archive) and Diagnostica '
                    '(Diagnostics).'
                ),
            ),
        ],
        (
            'You can export while night mode is on. Skycrome saves the colours produced by the '
            'engine. A screenshot records the red view.'
        ),
        'DISPLAY ONLY',
    ),
    (
        11, 'Check the field solution', 'M33info',
        (
            'Tap the field name or its information icon. The local solver compares star positions '
            'against 199 catalogued fields each time you open an image.'
        ),
        [
            (
                'Read the match',
                (
                    'The M33 example shows 18 stelle. These are stars matched to the catalogue. The '
                    'image contains many more stars. The match count also differs from the number '
                    'used to estimate blur.'
                ),
            ),
            (
                'Read scale and residual',
                (
                    'The scale is 3.35 arcseconds per working pixel. RMS 0.36 px describes the '
                    'typical positional mismatch in the fit. Check that the name and the location '
                    'on Mappa make sense together.'
                ),
            ),
            (
                'If no field is found',
                (
                    'Campo non risolto means the local search did not return a usable solution. You '
                    'can still process the image. Verify its data type and choose a suitable '
                    'profile manually.'
                ),
            ),
        ],
        (
            'The JPEG used here was 1290 × 1290. Skycrome suggested Galassia / equilibrato. Its '
            'report records 18 catalogue matches, 350 samples for colour balance and 483 samples '
            'for the blur estimate.'
        ),
        'M33  /  THREE DIFFERENT COUNTS',
    ),
    (
        12, 'Check the data type and mosaic', 'M42info',
        (
            'The field name, tonal history and number of panels answer different questions. Review '
            'each before changing the profile.'
        ),
        [
            (
                'Set Tipo di dati',
                (
                    'Leave Auto when the estimate fits the file. Choose Lineare for a stack that '
                    'still needs a stretch. Choose Già sviluppata for a photograph whose tones are '
                    'already visible. Bit depth alone cannot decide this.'
                ),
            ),
            (
                'Set Composizione',
                (
                    'Choose Mosaico for a stitched field or Singolo campo for one pointing. Auto · '
                    'Incerto means the evidence is inconclusive. Use what you know about the '
                    'capture.'
                ),
            ),
            (
                'Recalculate deliberately',
                (
                    'Ricalcola in automatico uses the new interpretation and suggests a fresh '
                    'profile. It also resets the output choices. Save any settings you need first, '
                    'then review Esporta again.'
                ),
            ),
        ],
        (
            'The Vaonis TIFF gave 251 matches and a field of about 2.9° × 6.0°. The app inferred a '
            'linear mosaic and proposed Campo automatico · M42. The reason is printed under each '
            'selector.'
        ),
        'CHECKED IN THE APP',
    ),
    (
        13, 'Read the local star map', 'map_close',
        (
            'Mappa is a labelled view of a solved field. Use it to check the identification before '
            'you accept the proposed processing profile.'
        ),
        [
            (
                'Open the map',
                (
                    'Tap Mappa beside the three image views. A disabled button means there is no '
                    'usable local solution. Changing a colour slider will not produce a new field '
                    'match.'
                ),
            ),
            (
                'Locate the marker',
                (
                    'Start with the image fitted to the screen. Tap Adatta to inspect the centre at '
                    '100%, then drag to the target. Here the M33 label points to the galaxy’s '
                    'bright centre.'
                ),
            ),
            (
                'Return to the photo',
                (
                    'Choose Finale to leave the map. Selecting Mappa turns off the split view. '
                    'Starting a comparison from the map brings you back to Finale. An edit also '
                    'returns you to the photograph.'
                ),
            ),
        ],
        (
            'For a separate labelled image, select Mappa stellare locale in Esporta. The optional '
            'online service on page 53 is a separate export action. The local map works without an '
            'API key.'
        ),
        'KEEP A LABELLED COPY',
    ),
    (
        14, 'Choose a processing profile', 'profile',
        (
            'Tap the wand beside the profile name. Read Consigliato and the explanation, then '
            'choose a starting point for the current subject.'
        ),
        [
            (
                'Match the light source',
                (
                    'Try Nebulosa intensa for bright emission and Galassia / equilibrato for a '
                    'galaxy. Pleiadi / nebulosa a riflessione favours reflected light. Delicato is '
                    'a gentler starting point.'
                ),
            ),
            (
                'Look for extended emission',
                (
                    'Nebulosa estesa / filtro dual-band suits diffuse emission. Emissione adattiva '
                    'appears on eligible developed fields. For uneven urban skies, check the mosaic '
                    'options offered for the input.'
                ),
            ),
            (
                'Apply one choice',
                (
                    'Leave Modalità on Sviluppo completo and tap Applica profilo. Compare with the '
                    'previous result using Undo. Usa suggerimento automatico restores the '
                    'recommendation and its starting values.'
                ),
            ),
        ],
        (
            'Changing profiles replaces the starting settings. Only a linear 16-bit TIFF offers '
            'Campo automatico and Mosaico lineare / cielo urbano. Developed images offer Mosaico / '
            'cielo urbano.'
        ),
        'PROFILE AVAILABILITY',
    ),
    (
        15, 'Run one processing module', 'mode',
        (
            'Use a single module to investigate a particular problem. For example, isolate noise '
            'reduction before adjusting the star layer.'
        ),
        [
            (
                'Select a module',
                (
                    'Open the wand panel and select the profile first. Under Modalità, try Rumore, '
                    'Stelle, Deconvoluzione, Dettaglio or Colore. Mosaic profiles also offer Fondo '
                    'mosaico.'
                ),
            ),
            (
                'Check the result',
                (
                    'Choose Rumore and tap Applica profilo. Look for grain in a dark patch and '
                    'retained detail at a faint edge. A linear source still needs a display '
                    'stretch. Some support controls remain available.'
                ),
            ),
            (
                'Return to full processing',
                (
                    'Reopen the panel, select Sviluppo completo and apply the profile. To recover '
                    'the exact earlier settings instead, use Undo before making further changes.'
                ),
            ),
        ],
        (
            'A module starts from the working source. Switching modules replaces the current '
            'recipe. To combine several adjustments, use Sviluppo completo and edit the relevant '
            'tabs.'
        ),
        'ONE MODULE AT A TIME',
    ),
    (
        16, 'Compare the same pixels', 'demo_s',
        (
            'The split rectangle beside the object name opens a movable divider. Use it to compare '
            'one feature at a time.'
        ),
        [
            (
                'Set up a reference',
                (
                    'Select Finale. Enlarge the photo first and move the area of interest to the '
                    'centre. On the Monkey Head, choose the notch on the right or a patch of faint '
                    'outer gas.'
                ),
            ),
            (
                'Drag across the feature',
                (
                    'Tap the split icon. Originale appears on the left and Elaborata on the right. '
                    'Slide the handle across one star and then a dark lane. Look for an abrupt '
                    'edge, a dark ring or a change in colour.'
                ),
            ),
            (
                'Compare two edits',
                (
                    'Turn off the split view and use Undo and Redo to alternate between two '
                    'recipes. Keep the same zoom and position. The split view always uses the '
                    'source on the left.'
                ),
            ),
        ],
        (
            'For a linear file, Skycrome applies one global stretch to the reference so you can see '
            'the scene. The left side is a display preview of the input. The original file stays '
            'unchanged.'
        ),
        'LINEAR INPUTS',
    ),
    (
        17, 'Inspect detail at 100%', 'm33detail',
        (
            'A small fitted image can conceal noise, sharp rings and missing faint stars. Alternate '
            'between the full field and a local inspection.'
        ),
        [
            (
                'Move between scales',
                (
                    'Tap Adatta from the fitted view to reach one working pixel per CSS pixel, '
                    'within the zoom limit. Tap the percentage to fit again. A double tap toggles '
                    'between fit and 2.5 times the fitted size.'
                ),
            ),
            (
                'Inspect three places',
                (
                    'Pinch to set the scale. With comparison off, drag to a bright star and its '
                    'neighbour, a faint dust lane and a patch of background. Keep a note of each '
                    'position for your next edit.'
                ),
            ),
            (
                'Hide the controls',
                (
                    'Tap the four-corner icon to expand the viewer. Use the same position in the '
                    'header to bring the controls back. Changing the view leaves the exported '
                    'dimensions alone.'
                ),
            ),
        ],
        (
            'At 100% on M33 the core fills the viewer. Return to Adatta before deciding how bright '
            'the galaxy should look as a whole. A pleasing core can still sit in a clipped outer '
            'disc.'
        ),
        'CHECK BOTH SCALES',
    ),
    (
        18, 'Separate the stars from the sky', 'demo_d',
        (
            'The buttons under the picture choose what you see. The tabs farther down choose what '
            'you edit. They work independently.'
        ),
        [
            (
                'Inspect Diffuso',
                (
                    'This view isolates the estimated diffuse light. Look for real wisps, dust '
                    'lanes and any circular residuals around bright stars. A smooth background can '
                    'still hide a loss of faint structure.'
                ),
            ),
            (
                'Inspect Stelle',
                (
                    'Look for the same stars in the isolated stellar contribution. Check nearby '
                    'pairs. If a compact knot of gas appears here, try a less sensitive separation '
                    'and inspect both views again.'
                ),
            ),
            (
                'Return to Finale',
                (
                    'Choose Finale to see the blend. The Stelle tab edits stellar controls even '
                    'when Finale is visible. The Stelle button under the picture only changes the '
                    'displayed layer.'
                ),
            ),
        ],
        (
            'For a starless image, select Diffuso e solo stelle when exporting. The file ending in '
            '_senza_stelle.png holds the diffuse result. Trace halos can remain around bright '
            'stars.'
        ),
        'LAYER CHECK',
    ),
    (
        19, 'Set black, white and gamma', 'm42_light_toni',
        (
            'Open Luce → Toni. The first four controls finish the combined image. Scroll down for '
            'the profile’s own stretch and local contrast controls.'
        ),
        [
            (
                'Leave headroom',
                (
                    'Nero and Bianco start at 0 and 255. Raising Nero clips dark values. Lowering '
                    'Bianco clips bright ones. Check the faintest edge and the brightest core '
                    'before moving either endpoint.'
                ),
            ),
            (
                'Adjust the midtones',
                (
                    'Gamma above 1 brightens midtones. Below 1 it darkens them. Try 1.05 before '
                    'changing Contrasto. That slider ranges from −100 to +100, with 0 neutral.'
                ),
            ),
            (
                'Choose the right stage',
                (
                    'Stretch brings a linear stack into view. Segnale lifts the signal on a '
                    'developed image when available. Contrasto locale changes the profile’s local '
                    'contrast, separately from the global Contrasto.'
                ),
            ),
        ],
        (
            'The Orion TIFF starts with Stretch at 57% and Contrasto locale at 43%. Gamma is still '
            '1.00. These numbers belong to different stages and should be judged separately.'
        ),
        'ORION  /  AUTOMATIC PROFILE',
    ),
    (
        20, 'Soften the edge of a nebula', 'light_cielo',
        (
            'If a cloud seems to stop at a black boundary, begin with Luce → Cielo. Keep both the '
            'bright gas and a patch of empty sky in view.'
        ),
        [
            (
                'Check the background',
                (
                    'Set Nero back to 0 in Toni. In Cielo, Fondo cielo at Auto keeps the profile’s '
                    'choice. A value from 1 to 70 requests a background level on the 0 to 255 '
                    'scale.'
                ),
            ),
            (
                'Make a gentle transition',
                (
                    'Try Morbidezza at 25% to soften low-contrast boundaries. Then try Veli deboli '
                    'at 15% to lift coherent faint signal. Compare after each change. Reverse the '
                    'lift if empty sky turns blotchy.'
                ),
            ),
            (
                'Watch the bright end',
                (
                    'Alte luci compresses bright diffuse regions. Use it for an intense core. If '
                    'the mosaic profile offers Transizione, check its starting value before adding '
                    'more softness.'
                ),
            ),
        ],
        (
            'Veli deboli in Luce lifts a faint feature. The control with the same name in Dettagli '
            '→ Rumore protects it during smoothing. Start with protection if the feature is already '
            'disappearing.'
        ),
        'TWO SIMILAR LABELS',
    ),
    (
        21, 'Remove an uneven sky gradient', 'horsehead_light_gradiente',
        (
            'A city mosaic can have a bright corner and real extended emission in the same area. '
            'Use Luce → Gradiente and compare several edges.'
        ),
        [
            (
                'Test the correction',
                (
                    'On this mosaic, switch Correggi il gradiente off, wait for the render, then '
                    'tap Undo to restore it. Compare opposite corners and the gaps between objects. '
                    'Mosaico sets the correction strength.'
                ),
            ),
            (
                'Protect genuine clouds',
                (
                    'If a red veil disappears, try Proteggi nubi at 30%. This reduces the influence '
                    'of likely emission on the background estimate. Check the Horsehead against the '
                    'strip of red light around it.'
                ),
            ),
            (
                'Choose a sampling scale',
                (
                    'Campioni ranges from 50% to 200%. Try 120% for a broader background model. '
                    'Smaller samples can follow a local gradient, but they can also mistake a large '
                    'cloud for sky.'
                ),
            ),
        ],
        (
            'If nebulosity fills almost the entire frame, there may be too little clear sky for a '
            'reliable estimate. Ease the correction to preserve the faint cloud.'
        ),
        'WHEN THE MODEL STRUGGLES',
    ),
    (
        22, 'Blend the two layers', 'light_fusione',
        (
            'Use Luce → Fusione to set the blend. Inspect a bright star over the nebula and another '
            'over dark sky before changing opacity.'
        ),
        [
            (
                'Compare the methods',
                (
                    'Addizione adds the layers and can reach white. Scherma reduces the star '
                    'contribution over an already bright background. Switch between them while '
                    'watching a star near the core.'
                ),
            ),
            (
                'Set the two contributions',
                (
                    'Diffuso here controls the diffuse contribution. For the other layer, go to '
                    'Stelle → Profilo → Opacità. Both start at 100%. Setting one to zero removes '
                    'that contribution from the blend.'
                ),
            ),
            (
                'Protect bright overlaps',
                (
                    'Raise Proteggi luci if a star merges with a bright patch of gas. Compare with '
                    'Alte luci in Cielo, which compresses the bright diffuse signal itself.'
                ),
            ),
        ],
        (
            'To rebuild the 8-bit result from the exported layers, add their RGB values once at '
            '100%. Skycrome already accounts for the blend in the exported stellar contribution. Do '
            'this even after using Scherma.'
        ),
        'RECOMBINE EXPORTED LAYERS',
    ),
    (
        23, 'Set the diffuse colour', 'color_diffuso',
        (
            'Open Colore → Diffuso. Keep a neutral area of sky, a faint edge and the strongest '
            'emission in view as you work.'
        ),
        [
            (
                'Choose a colour control',
                (
                    'Saturazione starts at 100% of the current colour. At 0% the diffuse layer '
                    'becomes monochrome before the curves. Vividezza gives more weight to colours '
                    'that are weak to begin with.'
                ),
            ),
            (
                'Correct a cast',
                (
                    'Raise Temperatura to warm the diffuse light or lower it to cool the image. '
                    'Positive Tinta moves towards magenta. Negative values move towards green. '
                    'Change one axis at a time.'
                ),
            ),
            (
                'Check excess green',
                (
                    'Riduci verde acts where green exceeds both red and blue. Start low and inspect '
                    'cyan areas. Compare the diffuse view with Finale before changing stellar '
                    'colour.'
                ),
            ),
        ],
        (
            'If the core looks right but the outskirts turn speckled, bring Vividezza back down. '
            'Inspect the same patch at 100% and check the chroma noise setting on page 31.'
        ),
        'COLOUR CHECK',
    ),
    (
        24, 'Retain structure in reds', 'cone_color_caldi',
        (
            'Colore → Caldi gives red, yellow and magenta their own saturation controls. Use the '
            'Cone Nebula to separate intensity from hue.'
        ),
        [
            (
                'Reduce one colour first',
                (
                    'If a bright rim looks uniformly red, try Rossi at −15%. Leave Gialli and '
                    'Magenta at 0% for the first check. Look for small differences between the rim '
                    'and the gas behind it.'
                ),
            ),
            (
                'Adjust the hue',
                (
                    'Tono rossi rotates the red range by up to 30° in either direction. A positive '
                    'change moves red towards yellow. A small negative change shifts it towards '
                    'magenta.'
                ),
            ),
            (
                'Compare neighbouring gas',
                (
                    'Inspect the cool patch near the upper cluster and the red wall around the dark '
                    'cone. These selective controls overlap gradually. Watch for a colour boundary '
                    'that follows the adjustment.'
                ),
            ),
        ],
        (
            'The built-in Cone example starts from a mixed field and adds 12% to Rossi. The '
            'Jellyfish example reduces Rossi by 8%. Use the structure in the image to decide which '
            'direction to try.'
        ),
        'TWO DIFFERENT RED NEBULAE',
    ),
    (
        25, 'Balance cyan and blue', 'cone_color_freddi',
        (
            'Colore → Freddi controls green, cyan and blue in the diffuse light. Keep the stars '
            'separate while judging reflection nebulosity.'
        ),
        [
            (
                'Find a cool reference',
                (
                    'Choose Diffuso under the photo. Locate a cool patch next to a brighter star. '
                    'Check whether it extends beyond the star’s halo and follows the surrounding '
                    'cloud.'
                ),
            ),
            (
                'Adjust one band at a time',
                (
                    'Try Ciano at +10% with Verdi and Blu unchanged. A positive Tono ciano rotates '
                    'cyan towards blue. Keep the rotation small while comparing the same patch.'
                ),
            ),
            (
                'Inspect the field again',
                (
                    'Return to Finale and fit the photo. Check the sky for broad blue patches. If '
                    'only the stars need changing, undo the diffuse adjustment and open Stelle → '
                    'Colore.'
                ),
            ),
        ],
        (
            'In the Cone example the warm and cool regions sit close together. The example uses '
            'Ciano +10% and Riduci verde 25%. A cyan star alone is a poor guide to the colour of '
            'the diffuse gas.'
        ),
        'NGC 2264  /  MIXED LIGHT',
    ),
    (
        26, 'Balance colour using stars', 'm33_color_profilo',
        (
            'Colore → Profilo changes the underlying development. Check these settings before '
            'applying selective colour changes or curves.'
        ),
        [
            (
                'Choose a reference',
                (
                    'Bilancia sulle stelle estimates colour balance from suitable stars. Compare on '
                    'and off at the same zoom. Check the sky and galaxy too. This switch is absent '
                    'on the dedicated TIFF mosaic path.'
                ),
            ),
            (
                'Read the profile controls',
                (
                    'Saturazione here is the profile’s starting strength. Tinta malva appears for a '
                    'developed galaxy image. Rosso Hα emphasises the red emission appearance. '
                    'Calore cielo changes the warmth of the background.'
                ),
            ),
            (
                'Verify the effect',
                (
                    'Compare a pale galaxy core with a cooler outer arm. Inspect elaborazione.json '
                    'after export if you need to confirm whether the engine applied the balance and '
                    'how many samples it used.'
                ),
            ),
        ],
        (
            'For M33 the report records stellar_balance_applied as true and stellar_balance_samples '
            'as 350. This is a visual colour estimate. For photometric work, retain the original '
            'data.'
        ),
        'CHECKED IN THE REPORT',
    ),
    (
        27, 'Reduce stars without losing them', 'ic443_stars_profilo',
        (
            'Use Stelle → Profilo. Choose one bright star with a faint companion. Keep them in view '
            'while changing size, brightness and opacity.'
        ),
        [
            (
                'Start with Diametro',
                (
                    'Try 95% before going smaller. The 50% to 150% range changes the width around '
                    'existing peaks. The value is an approximate visual adjustment. It does not '
                    'specify a measured star width.'
                ),
            ),
            (
                'Choose how to dim the field',
                (
                    'Luminosità changes star brightness with some protection near white. Opacità '
                    'sets how much of the stellar layer enters the blend. Avoid lowering both while '
                    'you judge diameter.'
                ),
            ),
            (
                'Check the faint companions',
                (
                    'Raise Stelle deboli to 35% if small peaks fade. Riduci aloni attenuates the '
                    'outer wings. Stop if a star looks punched out or a dark edge forms around it.'
                ),
            ),
        ],
        (
            'If a star is missing from the separated layer, protection cannot bring it back. Check '
            'the original and the separation threshold on the next page before reducing the '
            'diameter further.'
        ),
        'KEEP A REFERENCE PAIR',
    ),
    (
        28, 'Check star separation', 'ic443_stars_separa',
        (
            'In a crowded field, a bright knot of gas can look like a star. Inspect both layers at '
            'the same position before changing Stelle → Separa.'
        ),
        [
            (
                'Look for missed stars',
                (
                    'Set Opacità and Luminosità to 100% and the stellar Nero to 0 for this test. If '
                    'a distinct point is still missing from Stelle, lower Soglia from 100% to 90%. '
                    'Inspect again after rendering.'
                ),
            ),
            (
                'Check false detections',
                (
                    'If grains or small knots move into the star layer, return towards 100% or '
                    'higher. The allowed range is 60% to 150%. Seconda separazione can help with '
                    'residual stars in a crowded field.'
                ),
            ),
            (
                'Review the profile',
                (
                    'Riduzione sets the underlying star reduction. Arrotonda corrects star shape. '
                    'Compare the bright star in IC 443 and the small stars beside it before adding '
                    'more diameter reduction.'
                ),
            ),
        ],
        (
            'If a star is present in Stelle but barely visible in Finale, check Opacità and '
            'Luminosità first. A detection problem and a blending problem require different '
            'adjustments.'
        ),
        'TROUBLESHOOTING',
    ),
    (
        29, 'Tune stellar colour separately', 'ic443_stars_colore',
        (
            'Stelle → Colore adjusts stellar colour. It is useful when the nebula already has the '
            'colour you want but the stars look too vivid or too pale.'
        ),
        [
            (
                'Isolate the star field',
                (
                    'Tap Stelle below the picture. Check a few small stars as well as a large one. '
                    'A white clipped centre may carry little colour, so look just outside it.'
                ),
            ),
            (
                'Set Saturazione',
                (
                    'Start at 100%. Try 90% to calm coloured edges or 110% to strengthen subtle '
                    'differences. The full range is 0% to 200%. Compare with the original after the '
                    'change.'
                ),
            ),
            (
                'Set the colour direction',
                (
                    'Use positive Temperatura for warmer stars and negative values for cooler ones. '
                    'Tinta moves towards magenta or green. Return to Finale to check the balance '
                    'with the gas.'
                ),
            ),
        ],
        (
            'Bilancia sulle stelle uses star samples to estimate an overall correction. The three '
            'controls shown here change the stellar layer itself. If the sky also needs a '
            'correction, review page 26.'
        ),
        'TWO WAYS TO USE STARS',
    ),
    (
        30, 'Add optional diffraction spikes', 'spiked_detail',
        (
            'Stelle → Spike adds an artistic effect to selected bright stars. Keep a clean export '
            'if you also want a record of the captured field.'
        ),
        [
            (
                'Set the strength',
                (
                    'Intensità above 0% replaces any spike effect supplied by the profile. To '
                    'remove the effect entirely, set Intensità and Dal profilo to zero where both '
                    'appear.'
                ),
            ),
            (
                'Choose the stars',
                (
                    'Soglia selects candidates relative to the brightest eligible peak. Raise it to '
                    'include fewer stars. The effect draws four rays on up to 12 detected stars.'
                ),
            ),
            (
                'Check at full size',
                (
                    'Lunghezza covers 20% to 200%. Angolo rotates the rays from 0° to 89°. Zoom in '
                    'and inspect the result where a bright star sits near a filament. Keep the '
                    'filament readable.'
                ),
            ),
        ],
        (
            'The pictured Cone field uses Intensità 60%, Lunghezza 100%, Angolo 12° and Soglia 55%. '
            'These rays are synthetic. The worked comparison on page 43 uses the example recipe '
            'without added spikes.'
        ),
        'OPTIONAL EFFECT',
    ),
    (
        31, 'Reduce noise in small steps', 'detail_rumore',
        (
            'Open Dettagli → Rumore. If a faint veil has been smoothed away, reduce Dosaggio before '
            'increasing sharpness or contrast.'
        ),
        [
            (
                'Scale the current recipe',
                (
                    'Try 90% instead of 100%. Dosaggio scales Luminanza, Crominanza and Pulizia '
                    'fondo where available. At 0% it switches off dedicated noise reduction. Star '
                    'separation still runs.'
                ),
            ),
            (
                'Separate grain and colour',
                (
                    'Adjust Luminanza for light and dark specks. Adjust Crominanza for coloured '
                    'flecks. Use Solo cielo when the background needs more smoothing than the '
                    'nebula.'
                ),
            ),
            (
                'Protect weak structure',
                (
                    'Scroll to Veli deboli and Trama. Try 30% protection for faint gas, then add '
                    'texture cautiously. Scala rumore below 100% retains more structure. Above 100% '
                    'it tackles broader patches.'
                ),
            ),
        ],
        (
            'On the included image, 90% scales the 76% luminance setting to 68.4% and the 96% '
            'chroma setting to 86.4%. The two base sliders still show their original values.'
        ),
        'HOW DOSAGGIO WORKS',
    ),
    (
        32, 'Use adaptive deconvolution', 'm33_detail_deconvoluzione',
        (
            'Deconvolution estimates how much a point of light has spread. Skycrome measures stars '
            'across the field and adapts the correction locally.'
        ),
        [
            (
                'Check the estimate',
                (
                    'In Dettagli → Deconvoluzione, enable Deconvoluzione adattiva. The point spread '
                    'function (PSF) describes the apparent blur. The engine skips recovery if fewer '
                    'than eight reliable star samples are available.'
                ),
            ),
            (
                'Set two strengths',
                (
                    'Diffuso controls recovery in the extended subject. Stelle controls the stars. '
                    'Adjust them separately. If the arms improve but star cores look hard, lower '
                    'Stelle first.'
                ),
            ),
            (
                'Test Scala PSF carefully',
                (
                    'Start at 100% of the measured width. Try steps of 5% within the 60% to 160% '
                    'range. Check bright rims and adjacent dark gaps. Increase Anti anelli if new '
                    'rings appear.'
                ),
            ),
        ],
        (
            'The M33 run used 483 PSF samples across 49 tiles. Its median full width at half '
            'maximum was 5.215 working pixels. A JPEG carries earlier processing, so this measures '
            'apparent blur in that file.'
        ),
        'M33  /  MEASURED BLUR',
    ),
    (
        33, 'Choose a scale for fine detail', 'detail_scale',
        (
            'Dettagli → Scale changes how the diffuse deconvolution correction is distributed. The '
            'three bands overlap and follow the local star width.'
        ),
        [
            (
                'Check the prerequisites',
                (
                    'Turn on adaptive deconvolution and make sure its Diffuso strength is above '
                    'zero. Leave all three scales at 0% to see what the starting correction does.'
                ),
            ),
            (
                'Start with the middle band',
                (
                    'Try Media at +15% on a filament. If the edge remains soft, try Fine at +5%. '
                    'Use Ampia for larger structures. At −100% the selected share falls to zero. At '
                    '+100% it doubles before safeguards.'
                ),
            ),
            (
                'Limit noise recovery',
                (
                    'Return to Deconvoluzione and scroll down. Try Soglia rumore at 20% to restrain '
                    'weak, noisy detail. Raising Regolarità above 100% makes the correction more '
                    'conservative on both layers.'
                ),
            ),
        ],
        (
            'When a sharp rim gains a second bright or dark line, lower recovery and check Anti '
            'anelli. If the sky becomes gritty, lower Fine and compare the background before '
            'changing the noise settings.'
        ),
        'RINGS OR GRAIN',
    ),
    (
        34, 'Shape local contrast', 'm33_detail_nitidezza',
        (
            'Dettagli → Nitidezza changes the appearance of the developed diffuse layer. Use it '
            'after inspecting the noise and checking the star profiles.'
        ),
        [
            (
                'Choose one structure',
                (
                    'Start with the visible profile control Nitidezza. Use Dettagli fini for '
                    'delicate texture, Strutture medie for filaments or arms and Strutture ampie '
                    'for larger clouds.'
                ),
            ),
            (
                'Make a small comparison',
                (
                    'Increase Strutture medie by 10 points. Inspect a spiral arm at 100% and then '
                    'fit the field. If the arm just gains a bright border, undo the change.'
                ),
            ),
            (
                'Reduce harsh detail',
                (
                    'These three adjustments can also go negative. Try a small reduction in '
                    'Dettagli fini if the sky is clean but knots inside the subject look rough. '
                    'Keep the larger structures unchanged.'
                ),
            ),
        ],
        (
            'The Scale controls on page 33 change the recovery step. Nitidezza adjusts local '
            'contrast later. Work with one group at a time so you can identify the source of a '
            'halo.'
        ),
        'TWO STAGES OF DETAIL',
    ),
    (
        35, 'Shape an RGB curve', 'curves_edited',
        (
            'In Curve, choose Finale and RGB. The diagonal is the unchanged response. Moving a '
            'point upwards makes that part of the tonal range brighter.'
        ),
        [
            (
                'Read the four anchors',
                (
                    'Inputs stay fixed at 32, 64, 128 and 192. Their neutral outputs are the same '
                    'four numbers. The left side represents shadows and the right side represents '
                    'highlights.'
                ),
            ),
            (
                'Try a shadow lift',
                (
                    'Drag the second point upwards or scroll to Ingresso 64 and enter 76. Leave the '
                    'other values at 32, 128 and 192. Check the transition into the dark sky while '
                    'watching the outer edge of the nebula.'
                ),
            ),
            (
                'Reset the selected curve',
                (
                    'Scroll down and tap Ripristina curva RGB. This restores the selected curve. To '
                    'undo the last single point change instead, use the left arrow in the edit bar.'
                ),
            ),
        ],
        (
            'The graph shown uses outputs 32, 76, 128 and 192. Each output must be an integer from '
            '1 to 254 and higher than the preceding value. The controls prevent neighbouring points '
            'from crossing.'
        ),
        'CHECKED IN THE APP',
    ),
    (
        36, 'Adjust one colour channel', 'm33_curves_diffuse_red',
        (
            'A colour curve changes one tonal range within one layer. Start from the RGB curve, '
            'then decide whether a single colour still needs work.'
        ),
        [
            (
                'Choose the layer and channel',
                (
                    'Select Curve → Diffuso, then Rosso, Verde or Blu. Tap Diffuso below the '
                    'picture as well if you want to inspect the layer by itself. The two selectors '
                    'serve different purposes.'
                ),
            ),
            (
                'Make a small correction',
                (
                    'For a red cast in the midtones, try lowering Rosso at Ingresso 128 from 128 to '
                    '124. Leave 32, 64 and 192 unchanged for the test. Check both the galaxy and a '
                    'patch of sky.'
                ),
            ),
            (
                'Review the combined light',
                (
                    'Tap Finale under the photo. If the stars now seem too blue, check their layer '
                    'before changing the global curves. Restore the selected red curve with '
                    'Ripristina curva Rosso.'
                ),
            ),
        ],
        (
            'Within each tonal stage the engine applies black and white points, then gamma and '
            'contrast, then the RGB curve and finally the individual channels. A change early in '
            'the chain can alter later colours.'
        ),
        'ORDER OF OPERATIONS',
    ),
    (
        37, 'Set levels for a single layer', 'curves_stelle_more',
        (
            'Choose Curve → Stelle or Curve → Diffuso. Scroll below the graph, four point values '
            'and curve reset to reach Livelli.'
        ),
        [
            (
                'Work on just the stars',
                (
                    'Use the Stelle level controls to change the stellar black point, white point, '
                    'gamma or contrast before blending. Begin with a small gamma adjustment and '
                    'watch a faint companion.'
                ),
            ),
            (
                'Open the diffuse shadows',
                (
                    'Select Diffuso and RGB. Try outputs 35, 67, 128 and 192 to lift the low end '
                    'gently. Return to Livelli if a change to the whole layer would be simpler.'
                ),
            ),
            (
                'Finish the composite',
                (
                    'The layer corrections happen before fusion. The final curve follows the blend. '
                    'Use Luce → Toni for global levels. Changing the channel does not create '
                    'another set of layer levels.'
                ),
            ),
        ],
        (
            'When a star is visible in the original but vanishes in the result, check the stellar '
            'black point as well as the separation threshold. Moving Nero up can remove a weak peak '
            'that was correctly isolated.'
        ),
        'A FAINT STAR DISAPPEARS',
    ),
    (
        38, 'Monkey Head • retain faint gas', 'recover',
        (
            'Start with Apri → Esempio incluso. This exercise uses the bundled NGC 2174 image. You '
            'can reproduce every step without another file.'
        ),
        [
            (
                'Restore the starting view',
                (
                    'Choose the full Nebulosa intensa profile. Reset any earlier Gamma exercise. '
                    'Double tap to enlarge the nebula. Notice the faint upper edge, the small '
                    'central stars and the notch on the right.'
                ),
            ),
            (
                'Reduce the overall smoothing',
                (
                    'Open Dettagli → Rumore. Change Dosaggio from 100% to 90%. Wait for Sviluppo '
                    'completato, then inspect the Diffuso view. Leave Luminanza at 76% and '
                    'Crominanza at 96%.'
                ),
            ),
            (
                'Protect the cloud',
                (
                    'Scroll down. Set Veli deboli to 30% and Solo cielo to 25%. This keeps more '
                    'faint structure while smoothing mainly the empty background. Check the same '
                    'patch at 100%.'
                ),
            ),
        ],
        (
            'The local solve found 23 matches. The full development measured 1,181 star profiles '
            'across 40 tiles. The reduction and protection values above are a manual exercise, '
            'separate from the four built-in examples.'
        ),
        'NGC 2174  /  PNG  /  1536 × 864',
    ),
    (
        39, 'Monkey Head • check the boundary', 'pair_NGC2174',
        (
            'Continue from page 38. The two photographs show the same area of the input and the '
            'completed six-control exercise.'
        ),
        [
            (
                'Soften the outer edge',
                (
                    'In Luce → Cielo, set Morbidezza to 25% and Veli deboli to 15%. Leave Fondo '
                    'cielo on Auto. Look for a gradual change from the top of the red cloud into '
                    'the dark field.'
                ),
            ),
            (
                'Keep the central stars',
                (
                    'Open Stelle → Profilo and set Stelle deboli to 35%. The intense profile '
                    'already reduces the field strongly. Leave Diametro, Luminosità and Opacità at '
                    '100% for this comparison.'
                ),
            ),
            (
                'Decide what to keep',
                (
                    'Check the small stars within the nebula and the dark notch on the right. If '
                    'the empty field looks mottled, first undo the faint lift. If more protection '
                    'is needed, revisit the noise controls on page 38.'
                ),
            ),
        ],
        (
            'Save this trial with the bookmark before opening a new image. A useful name is “Monkey '
            'Head 90”. Compare it with the original automatic recipe using Undo or a separate '
            'export.'
        ),
        'SAVE THE EXPERIMENT',
    ),
    (
        40, 'M33 • reveal the spiral arms', 'm33zoom',
        (
            'This example starts with a developed, square JPEG. Use the spiral arms to judge colour '
            'and the small stars across them to judge separation.'
        ),
        [
            (
                'Check the starting profile',
                (
                    'Open the original with the 2048 px limit. Check M33 and Già sviluppata. Use '
                    'Galassia / equilibrato with Sviluppo completo. The profile keeps Bilancia '
                    'sulle stelle on.'
                ),
            ),
            (
                'Apply the M33 example',
                (
                    'Tap the bookmark next to the wand. Under Esempi di regolazione choose M33 · '
                    'Triangolo. This immediately replaces the extra settings. Wait for the result '
                    'before zooming in.'
                ),
            ),
            (
                'Read the colour changes',
                (
                    'Under Colore → Diffuso the example sets Vividezza to +38%, Temperatura to −22% '
                    'and Tinta to +8%. In Freddi it raises Blu by 16%. Compare the arms and the '
                    'pale nucleus.'
                ),
            ),
        ],
        (
            'The report identifies the input as Display P3 converted to sRGB. For a fair '
            'comparison, use the same source file, working size and colour conversion. A re-saved '
            'JPEG may look different.'
        ),
        'M33  /  JPEG  /  1290 × 1290',
    ),
    (
        41, 'M33 • judge colour and texture', 'pair_M33',
        (
            'Compare the mottled sky in the source with the finished galaxy. Judge faint arm '
            'texture separately from the colour of the core.'
        ),
        [
            (
                'Check the diffuse curve',
                (
                    'Open Curve → Diffuso → RGB. The M33 example sets the four outputs to 30, 65, '
                    '145 and 202. This lifts the middle of the disc while keeping the darkest '
                    'anchor slightly below neutral.'
                ),
            ),
            (
                'Inspect the field stars',
                (
                    'Diametro is 86%, Luminosità 88% and Stelle deboli 30%. Compare the small '
                    'points crossing the arms with the isolated stars outside the galaxy. Increase '
                    'diameter first if the stars look too hard.'
                ),
            ),
            (
                'Tame speckles and hard edges',
                (
                    'If the outskirts show blue and purple speckles, lower Vividezza from +38% '
                    'towards +20%. For harsh arms, reduce Strutture medie from +42%. Test one '
                    'change at a time.'
                ),
            ),
        ],
        (
            'The original and example use the same crop. The example changes both tone and colour. '
            'The visible violet cast is a processing choice. Reduce Tinta malva in Colore → Profilo '
            'if you prefer a more neutral disc.'
        ),
        'READ THE COLOUR AS AN EDIT',
    ),
    (
        42, 'Cone Nebula • keep mixed colours', 'coneclose',
        (
            'In NGC 2264 a dark cone stands against red emission. The cooler patch around the '
            'bright cluster above it needs a different colour treatment.'
        ),
        [
            (
                'Start with the WebP',
                (
                    'Use the full 1536 × 864 frame. The solver found 36 matches. In the field '
                    'information the app reports red emission and cooler diffuse light in the same '
                    'field.'
                ),
            ),
            (
                'Apply the matching example',
                (
                    'Begin with Emissione adattiva. Tap the bookmark and choose NGC 2264 · Nebulosa '
                    'Cono. Keep the two regions in view while the new recipe renders.'
                ),
            ),
            (
                'Check the transition',
                (
                    'In Luce → Cielo inspect Morbidezza at 45% and Veli deboli at 65%. Compare the '
                    'dark tip with the cloud on each side. The silhouette should remain distinct '
                    'even as the faint gas becomes more visible.'
                ),
            ),
        ],
        (
            'The example also sets Veli deboli under Dettagli → Rumore to 35% and Solo cielo to '
            '25%. These two settings protect or smooth detail. The 65% control shown here changes '
            'brightness.'
        ),
        'NGC 2264  /  WEBP  /  1536 × 864',
    ),
    (
        43, 'Cone Nebula • inspect the cluster', 'pair_NGC2264',
        (
            'Use the bright upper cluster, the cool patch beside it and the dark tip near the lower '
            'centre as three fixed inspection points.'
        ),
        [
            (
                'Separate the colours',
                (
                    'The example sets Rossi to +12%, Ciano to +10% and Tono rossi to −4°. Check the '
                    'transition where the cool patch meets the red cloud. Leave the star colour '
                    'unchanged for this test.'
                ),
            ),
            (
                'Review the stars',
                (
                    'Open Stelle → Profilo. Diametro is 89%, Luminosità 91% and Stelle deboli 25%. '
                    'If a group appears sparse, examine the isolated stars before reducing the '
                    'separation threshold.'
                ),
            ),
            (
                'Look at the tip',
                (
                    'The diffuse RGB outputs are 31, 76, 144 and 198. If the dark tip gains a '
                    'bright border, decrease Dettagli fini from +25%. If the sky looks flat, first '
                    'reduce the lift in Luce → Cielo.'
                ),
            ),
        ],
        (
            'The same warm and cool patches should stay in the same places as you toggle the edit. '
            'Look for changes in their relative strength. The example applies no artificial spikes.'
        ),
        'COLOUR AND SHAPE',
    ),
    (
        44, 'Jellyfish • restrain a bright star', 'iczoom',
        (
            'The IC 443 field contains a thin red arc and a broad bright star to its right. Adjust '
            'the star without flattening the arc.'
        ),
        [
            (
                'Read the recommendation',
                (
                    'Open the developed WebP. The local solution matched 27 stars. The '
                    'recommendation reports coherent red emission in 20% of the sampled areas and '
                    'flags the wide star for separate treatment.'
                ),
            ),
            (
                'Apply the Jellyfish example',
                (
                    'Use Emissione adattiva, open the bookmark and tap IC 443 · Nebulosa Medusa. '
                    'Under Stelle → Profilo check Diametro 84%, Luminosità 88% and Riduci aloni '
                    '40%.'
                ),
            ),
            (
                'Inspect at 100%',
                (
                    'Pan to the right of the arc. Check the centre, outer glow and small '
                    'neighbouring stars. The example uses Stelle deboli 30%. If the centre looks '
                    'abruptly cut out, lower Riduci aloni before shrinking it further.'
                ),
            ),
        ],
        (
            'A star can have a white core and real light in its outer wings. Preserve a little of '
            'the glow. If the peak itself is missing from Stelle, review Soglia in Separa on page '
            '28.'
        ),
        'IC 443  /  WEBP  /  1536 × 864',
    ),
    (
        45, 'Jellyfish • follow the fine arc', 'pair_IC443',
        (
            'Keep the star on the right as a reference. Trace the red arc from the bright crest '
            'down into the weaker branches of the shell.'
        ),
        [
            (
                'Keep differences in red',
                (
                    'The example sets Rossi to −8% and Fondo cielo to 24. If the bright crest '
                    'becomes a single flat colour, reduce the red saturation a little more before '
                    'adding contrast.'
                ),
            ),
            (
                'Check for ringing',
                (
                    'Dettagli → Scale has Fine at +25%. Anti anelli is 35% in Deconvoluzione. If a '
                    'dark duplicate line follows the arc, reduce Fine and compare the same edge '
                    'after rendering.'
                ),
            ),
            (
                'Compare at two scales',
                (
                    'The example uses Dettagli fini +45% and Strutture medie +38%. Inspect grain at '
                    '100%. Fit the entire field to check if the finer filaments still look '
                    'connected to the rest of the shell.'
                ),
            ),
        ],
        (
            'Both views show the same crop. To compare the automatic profile with the example '
            'directly, tap Undo immediately after applying the example. Redo restores it.'
        ),
        'BEFORE AND AFTER',
    ),
    (
        46, 'Orion • develop a linear mosaic', 'm42core',
        (
            'This Vespera Passenger TIFF was captured from Milan. Bright M42 and much fainter '
            'emission near the Horsehead share a long strip of sky.'
        ),
        [
            (
                'Check the full source',
                (
                    'Use Apri → File and the 2048 px limit. Confirm TIFF 16 bit, Lineare and '
                    'Mosaico. Set Campo automatico · M42 if needed. The working image measures 976 '
                    '× 2048.'
                ),
            ),
            (
                'Start from the background',
                (
                    'The profile corrects the mosaic background before stretching the signal. '
                    'Inspect the gaps between objects. Return to Luce → Gradiente if one part of '
                    'the sky remains markedly brighter.'
                ),
            ),
            (
                'Apply the Orion example',
                (
                    'Use the bookmark and select M42 · Orione. In Luce → Cielo the example sets '
                    'Fondo cielo to 21, Morbidezza to 45% and Alte luci to 64%. Inspect the bright '
                    'centre at 100%.'
                ),
            ),
        ],
        (
            'The full TIFF and the downloadable practice file share the same working dimensions '
            'here. Only the original 3443 × 7226 file contains the finer detail that Skycrome can '
            'recover on export.'
        ),
        'ORIGINAL AND PRACTICE FILE',
    ),
    (
        47, 'Orion • check the Horsehead', 'pair_M42',
        (
            'Move to the lower end of the same mosaic. The dark silhouette and the neighbouring '
            'Flame Nebula test how the edit treats weak red emission.'
        ),
        [
            (
                'Read the comparison',
                (
                    'The upper crop is the app’s globally stretched input preview. The lower crop '
                    'comes from the developed Orion example. The two views cover the same working '
                    'pixels.'
                ),
            ),
            (
                'Protect the silhouette',
                (
                    'The example sets Veli deboli in Luce to 55% and keeps the profile’s '
                    'Transizione at 85%. Check the dark notch against the red curtain. If the '
                    'surrounding sky turns hazy, reduce the lift first.'
                ),
            ),
            (
                'Check both ends again',
                (
                    'Fit the entire mosaic and compare its corners. Revisit the bright core before '
                    'exporting. A setting that helps the Horsehead may flatten M42. Save separate '
                    'presets if you prefer two interpretations.'
                ),
            ),
        ],
        (
            'Check the exported PNG at 100%. The native TIFF renderer reduces artificial rings '
            'around stellar cores while retaining broad glows. Compare a faint companion and the '
            'surrounding cloud before reducing the stars further.'
        ),
        'INSPECT THE FULL-SIZE PNG',
    ),
    (
        48, 'Save a reusable preset', 'newpreset',
        (
            'A preset stores settings you can apply again. Exporting stores rendered files. Do both '
            'if you want to revisit the edit and keep its finished appearance.'
        ),
        [
            (
                'Start from a checked image',
                (
                    'Wait for Sviluppo completato. Tap the bookmark beside the wand and choose '
                    'Salva regolazioni attuali. The panel shows the current profile or module.'
                ),
            ),
            (
                'Name the recipe',
                (
                    'Give Nome a useful description such as “M33 • Quiet stars”. Check Telescopio '
                    'and Tipo di soggetto. You can edit these suggested tags. They help order your '
                    'presets when you open other files.'
                ),
            ),
            (
                'Save and verify',
                (
                    'Tap Salva. Reopen the bookmark and find your entry above Esempi di '
                    'regolazione. A preset does not contain the source image. Keep the stack and '
                    'note its working size.'
                ),
            ),
        ],
        (
            'Presets are JSON files in the Preset folder of the active archive. A new Skycrome '
            'installation normally uses Documents/Skycrome. Existing installations may continue '
            'using Documents/DwarfMini.'
        ),
        'WHERE SETTINGS LIVE',
    ),
    (
        49, 'Apply or replace a preset', 'applypreset',
        (
            'Open the source first. Confirm its interpretation and select the starting profile, '
            'then open the bookmark and choose a saved name.'
        ),
        [
            (
                'Choose how much to apply',
                (
                    'Leave Applica solo le regolazioni extra off to include compatible base '
                    'controls. Turn it on to retain the current base and replace the advanced '
                    'settings, tone adjustments, curves and noise amount.'
                ),
            ),
            (
                'Apply and compare',
                (
                    'Tap Applica preset. The active profile, field identification and input type '
                    'stay in place. Extras missing from the recipe return to neutral. Inspect '
                    'Finale, then use Undo to compare.'
                ),
            ),
            (
                'Replace with care',
                (
                    'Choose Sostituisci con le regolazioni attuali and confirm to overwrite that '
                    'preset. Elimina preset requires a separate confirmation. To keep both recipes, '
                    'save the variant under a new name.'
                ),
            ),
        ],
        (
            'The four examples under Esempi di regolazione apply their extra settings immediately. '
            'The field solver never selects one for you. The examples on pages 40 to 47 begin with '
            'the suggested full profile.'
        ),
        'BUILT-IN EXAMPLES',
    ),
    (
        50, 'Export the finished image', 'export',
        (
            'Tap Esporta (Export). You can save directly to a destination. To keep a second copy '
            'in Skycrome, enable Conserva una copia in archivio before saving.'
        ),
        [
            (
                'Check PNG finale',
                (
                    'For a large 16-bit TIFF, Original TIFF resolution starts on. It applies to '
                    'the final PNGs and separate layers. Maps and the comparison use the preview. '
                    'Check the dimensions at the top.'
                ),
            ),
            (
                'Choose a destination',
                (
                    'On iOS, tap Salva in File (Save to Files), Salva PNG in Foto (Save PNG to '
                    'Photos) or Condividi (Share). Choose Files for a FITS master. In a browser, '
                    'use Prepara download and tap each link.'
                ),
            ),
            (
                'Keep an archive if needed',
                (
                    'Salva in archivio saves a dated set locally. For just one layer or a JSON '
                    'report, scroll to Scegli singoli file. Save temporary files before closing '
                    'the panel. See page 52.'
                ),
            ),
        ],
        (
            'The example keeps the full 3443 × 7226 pixels. Diffuso e solo stelle adds two layers. '
            'Confronto con l’originale and Mappa stellare locale use the 976 × 2048 preview. PNG a '
            '16 bit adds a second rendering.'
        ),
        'ORION EXPORT OPTIONS',
    ),
    (
        51, 'Choose 16-bit PNG or FITS', 'fits_export',
        (
            'Use the 16-bit PNG for further work on the visible rendering. Choose a FITS master '
            'when you need the processed signal before the display stretch.'
        ),
        [
            (
                'Select the bit depth',
                (
                    'Check PNG a 16 bit to add a 16-bit rendering from a supported high-bit-depth '
                    'PNG, TIFF or FITS input. Bit depth controls tonal precision. Use the separate '
                    'TIFF resolution option to choose pixel dimensions.'
                ),
            ),
            (
                'Save the linear master',
                (
                    'Master FITS requires a linear FITS input. The output holds processed 32-bit '
                    'floating-point RGB values in relative units. It precedes the display edits. '
                    'Retain the source for calibration and original metadata.'
                ),
            ),
            (
                'Save to Files',
                (
                    'Select both boxes shown here, then tap Salva in File. Look for '
                    '_sviluppo_16bit.png and _master.fits. The regular _finale.png is also saved. '
                    'Apply a display stretch to view a dark master.'
                ),
            ),
        ],
        (
            'This example uses a 610 × 1280 linear FITS copy derived from the Orion TIFF. A FITS '
            'master needs a linear FITS input. Opening a TIFF directly gives you PNG options '
            'instead.'
        ),
        'CHECKED WITH A DERIVED FITS',
    ),
    (
        52, 'Retrieve and share the files', 'products',
        (
            'Salva in archivio opens Esportazione completata with a dated folder. To find the '
            'files later, choose Apri → Archivio or open Archivio from the three-dot menu.'
        ),
        [
            (
                'Select individual files',
                (
                    'In Pythonista, _finale.png starts selected. Clear it to send only the layer '
                    'or report you need. The recipe and report are in elaborazione.json. Direct '
                    'transfers omit the JSON files.'
                ),
            ),
            (
                'Choose the destination',
                (
                    'Salva in File accepts all the products. For Salva PNG in Foto, select PNG '
                    'files only. Condividi opens the share sheet and groups multiple selected '
                    'products into one ZIP.'
                ),
            ),
            (
                'Return to an edit',
                (
                    'File pronti holds temporary files unless you requested an archive. To resume '
                    'editing later, keep the original and save a preset. Reopen the original and '
                    'apply the preset to it.'
                ),
            ),
        ],
        (
            'To rebuild the 8-bit image, add _senza_stelle.png and _stelle_ridotte.png channel by '
            'channel at 100% in the same RGB encoding. Applying Screen a second time will change '
            'the result.'
        ),
        'EXTERNAL EDITOR',
    ),
    (
        53, 'Request an optional online map', 'online',
        (
            'Use the local map first. If you choose the external service, the online request is '
            'made as part of an export.'
        ),
        [
            (
                'Review what will be sent',
                (
                    'Open Esporta → Mappa online facoltativa. The request uses an Astrometry.net '
                    'API key, the image dimensions and up to 350 stellar centre positions. The '
                    'image file stays on the device.'
                ),
            ),
            (
                'Make a choice for this export',
                (
                    'Enter your key and check Autorizzo l’invio ad Astrometry.net per questa '
                    'esportazione only if you want to send those data. Tap Invia coordinate ed '
                    'esporta to proceed.'
                ),
            ),
            (
                'Keep the operation local',
                (
                    'Choose Indietro and select a local destination to export without sending '
                    'coordinates. The optional online service requires a connection and may fail '
                    'to identify a field.'
                ),
            ),
        ],
        (
            'This guide verifies the consent panel only. No API key was entered and no coordinates '
            'were submitted. The photographs, measurements and local maps in this guide came from '
            'the offline engine.'
        ),
        'PRIVACY CHECK',
    ),
    (
        54, 'Recover a closed photo picker', 'cancel',
        (
            'Use the control that belongs to the window you can still see. If the photo library '
            'disappears, check whether you see Apri or a loading message.'
        ),
        [
            (
                'The picker is still open',
                (
                    'Cancel inside the system picker. Skycrome cannot dismiss a visible system '
                    'window for you. If the Apri panel returns without an image, close it with × or '
                    'tap Foto again.'
                ),
            ),
            (
                'The loading message remains',
                (
                    'After a native panel disappears, tap × Annulla in the loading message. The app '
                    'drops its wait. If a new image has loaded, check its name. Otherwise you keep '
                    'the previous image and edits.'
                ),
            ),
            (
                'Use an alternative route',
                (
                    'If Pythonista is still waiting for a native panel, use Foto or File dalla '
                    'pagina. For a stalled default photo library, try Foto con Pythonista under '
                    'Altri metodi di apertura. Page uploads allow up to 300 MiB.'
                ),
            ),
        ],
        (
            'After recovery, confirm the image name and save any work you need. If a system '
            'transfer has already begun, resource release may take longer. The journal on page 55 '
            'helps identify the last completed step.'
        ),
        'PICKER RECOVERY',
    ),
    (
        55, 'Read and save the diagnostic log', 'diagnosis',
        (
            'Tap the status strip at the bottom or choose Diagnostica in the three-dot menu. You '
            'can save the log without searching for its filename.'
        ),
        [
            (
                'Find the last action',
                (
                    'Read the final FASE line and look for VISTA, SALVATA or ANNULLATA. A picker '
                    'prompt without a later transfer line tells you where the record stops. It '
                    'does not establish why the picker closed.'
                ),
            ),
            (
                'Interpret memory and time',
                (
                    'RSS attuale is current resident memory. Memoria max is the process peak and '
                    'can stay high. A missing measurement shows n.d. Time spent in the native '
                    'selector is recorded separately from processing.'
                ),
            ),
            (
                'Keep a copy',
                (
                    'Choose Copia diario or Salva diario in File. A browser offers Scarica diario. '
                    'If Sessione precedente appears after a restart, choose Apri diario. Include '
                    'the source type, last action and working size when reporting an issue.'
                ),
            ),
        ],
        (
            'Look for TIFF in the log to compare the original dimensions with the working preview. '
            'If the original is unavailable, check free space and reopen it from File. Remove '
            'personal paths and names before sharing the log.'
        ),
        'TROUBLESHOOTING A TIFF EXPORT',
    ),
]
