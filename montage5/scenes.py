from gen import *
import os
S="Hand-drawn 2D anime film still, thin clean ink lines, soft cel shading, delicate painterly background, cinematic light. "
M="The same young man from the picture, same face, same short black hair, same short chin beard, "
N=" No text, no letters, no logos."
T="Keep everything identical, same drawing, same position, same background. Only change: "
J=[ # имя, образец, промпт
("T1o","T1",T+"his mouth is open wide while talking, showing upper teeth."),
("T1h","T1",T+"his mouth is slightly open while talking."),
("T1b","T1",T+"his eyes are closed, blinking."),
("T3","T1",M+"cream t-shirt and headphones around the neck, sits at a table talking into a studio podcast microphone, warm small room with coffee shelves and a lamp, medium close-up, mouth closed, friendly slight smile, looking at the viewer."),
("T2","T1",M+"cream t-shirt, medium shot, raises one index finger with a realization, eyebrows up, slight smile, mouth closed, bright coffee shop window behind."),
("02phone","T1",M+"cream t-shirt, sits at a cafe table looking thoughtfully at the smartphone in his hand, hand on chin, large empty space above his head, evening cafe."),
("03steppe","T1",M+"cream t-shirt, films himself with a smartphone at arm's length, wide golden Kazakh steppe with a white yurt, a horse and snowy mountains behind, sunset."),
("04crowd","T1","A cheerful group of young Kazakh people and an elder in a traditional felt hat, sitting together and watching one smartphone, smiling, cozy living room with a felt carpet with ornament, warm light. The man from the picture is not here."),
("05airport","T1",M+"cream t-shirt and dark jacket, walks with a suitcase through a bright airport hall, big windows with an airplane behind, full body shot, determined smile."),
("06stage","T1",M+"cream t-shirt and black barista apron, pours milk from a small steel pitcher into a cappuccino cup on a championship stage, spotlights, blurred audience behind, concentrated look down at the cup, medium shot."),
("07uz","T1",M+"cream t-shirt, holds a coffee cup and smiles, standing in front of the Registan square in Samarkand with turquoise domes and mosaic portals, sunny day, medium shot."),
("08kg","T1",M+"cream t-shirt and light jacket, holds a coffee cup, standing near the blue Issyk-Kul lake with snowy Tian Shan mountains and a yurt behind, clear morning, medium shot."),
("09msk","T1",M+"dark winter coat and scarf, holds a steaming coffee cup, standing on Red Square with Saint Basil's Cathedral colorful domes behind, evening, snow falling, medium shot."),
("10after","T1",M+"cream t-shirt and black barista apron, wipes the espresso machine after the competition, tired but happy smile, empty stage with spotlights and falling confetti, medium shot."),
("11reach","T1","Close-up of a hand holding a smartphone with a blank glowing screen, red hearts and small user icons flying out of the phone upward, dark blue evening background with bokeh."),
("12friends","T1","A group of four friends of different nationalities, Uzbek, Kyrgyz, Russian and Kazakh young people, talking lively and laughing at a cafe table with coffee cups, warm light. The man from the picture is not here."),
("13plan","T1",M+"cream t-shirt, sits at a wooden table and writes ideas in an open notebook, coffee cup and smartphone on a tripod beside, morning window light, view slightly from above."),
("14latte","T1","Extreme close-up of hands pouring milk from a steel pitcher into a cup of coffee, a beautiful white rosetta latte art on brown crema, steam, warm light. No face."),
("15stay","T1",M+"cream t-shirt, arms crossed, confident warm smile, looking at the viewer, standing behind the bar in his coffee shop, waist-up shot."),
("16shy","T1",M+"cream t-shirt, embarrassed smile, scratches the back of his head, one closed eye, a pile of thick books beside him on the table, light background, medium shot."),
("17study","T1",M+"cream t-shirt, studies at a desk at night, reading an open book under a warm desk lamp, steaming coffee cup, dark blue window with moon, side view."),
("18shop","T1","Wide view of a specialty coffee shop interior, two baristas in aprons work at an espresso machine, guests at tables, plants, big windows, morning sun rays. The man from the picture is not here."),
("19champ","T1","Wide shot of a barista championship: three baristas in black aprons at espresso machines on a stage, judges with clipboards in front, spotlights, big audience in the dark hall. The man from the picture is not here."),
("20speak","T1",M+"cream t-shirt, black apron and a thin headset microphone, speaks to two judges across the bar on a championship stage, open hand gesture, spotlights, side view."),
("21tools","T1","Top view of barista tools on a dark wooden table: portafilter with ground coffee, tamper, steel milk pitcher, digital scale, coffee beans, cup of espresso. No people."),
("22what","T1",M+"cream t-shirt, confused puzzled face, one eyebrow raised, hands spread in a shrug, plain warm orange background with a lot of empty space above his head, medium shot."),
("23cup","T1",M+"cream t-shirt and black apron, holds out a cup of cappuccino with a white heart latte art toward the viewer with both hands, warm happy smile, coffee shop behind, cup in the foreground."),
("T3o","T3",T+"his mouth is open while talking, showing upper teeth."),
("T2o","T2",T+"his mouth is open while talking, showing upper teeth."),
("T3b","T3",T+"his eyes are closed, blinking."),
]
if __name__=="__main__":
    only=sys.argv[1:];p=load()
    for i,(n,r,q) in enumerate(J):
        if only and n not in only or not only and os.path.exists(f"s/{n}.png"):continue
        same=q.startswith(T)
        rr=ref(f"s/{r}.png",None,(512,912) if same else (384,688))
        run(p,(q if same else S+q)+N,rr,f"s/{n}.png",512,912,11+i)
