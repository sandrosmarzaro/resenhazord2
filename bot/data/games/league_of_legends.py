LOL_ROLE_EMOJIS: frozendict[str, str] = frozendict(
    {
        'Fighter': '⚔️',
        'Tank': '🛡️',
        'Mage': '🔮',
        'Assassin': '🗡️',
        'Marksman': '🏹',
        'Support': '💚',
    }
)

# From the "key" of each spell in Data Dragon's summoner.json.
LOL_SPELL_BY_ID: frozendict[int, str] = frozendict(
    {
        1: 'Cleanse',
        3: 'Exhaust',
        4: 'Flash',
        6: 'Ghost',
        7: 'Heal',
        11: 'Smite',
        12: 'Teleport',
        14: 'Ignite',
        21: 'Barrier',
    }
)

LOL_SPELL_EMOJIS: frozendict[str, str] = frozendict(
    {
        'Flash': '✨',
        'Ignite': '🔥',
        'Teleport': '🌀',
        'Smite': '⚡',
        'Heal': '💚',
        'Exhaust': '🌪️',
        'Ghost': '👻',
        'Cleanse': '💧',
        'Barrier': '🛡️',
    }
)

LOL_ITEM_EMOJIS: frozendict[str, str] = frozendict(
    {
        'Malevolência': '🟣',
        'Chama Sombria': '💜',
        'Ampulheta de Zhonya': '🛡️',
        'Sapatos do Feiticeiro': '👟',
        "Doran's Ring": '💍',
        'Health Potion': '❤️',
        'Infinity Edge': '🔫',
        'Runaans Hurricane': '⚔️',
        'Rapid Firecannon': '💨',
        'Stormrazor': '🌩️',
        'Phantom Dancer': '👻',
        "Lord Dominik's Regards": '💀',
        'Mortal Reminder': '💔',
        'The Collector': '🎯',
        'Galeforce': '🌪️',
        'Kraken Slayer': '⚡',
        'Immortal Shieldbow': '🛡️',
        'Blade of the Ruined King': '🗡️',
        "Wit's End": '🧠',
        'Terminus': '✴️',
        'Mercurial Scimitar': '⚔️',
        'Bloodthirster': '🩸',
        "Death's Dance": '💀',
        'Chempunk Chainsword': '⛓️',
        'Guardian Angel': '👼',
        'Muramana': '💧',
        'Manamune': '📜',
        "Serylda's Grudge": '❄️',
        'Black Cleaver': '🪓',
        "Youmuu's Ghostblade": '🌑',
        'Duskblade of Draktharr': '🦂',
        'Eclipse': '🌘',
        "Prowler's Claw": '🐾',
        'Axiom Arc': '📐',
        "Anathema's Chains": '⛓️',
        "Randuin's Omen": '🛡️',
        'Frozen Heart': '💎',
        'Sunfire Aegis': '🔥',
        'Thornmail': '🌵',
        'Abyssal Mask': '🎭',
        'Kaenic Rookern': '🪨',
        'Unending Despair': '💀',
        'Force of Nature': '🌬️',
        'Spirit Visage': '👺',
        'Chemtech Putrifier': '🧪',
        "Mikael's Blessing": '✨',
        'Ardent Censer': '📿',
        'Redemption': '💖',
        'Imperial Mandate': '👑',
        'Harmonic Echo': '🎵',
        'Dream Maker': '💫',
        'Bloodsong': '🎶',
        'Voltaic Cyclosword': '⚡',
    }
)
