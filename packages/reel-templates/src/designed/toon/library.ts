/** Every drawn thing by name, with the other words people use for it. */
import type { Thing } from './kit';
import { FURNITURE } from './Furniture';
import { THINGS } from './Things';

export const LIBRARY: Record<string, Thing> = { ...THINGS, ...FURNITURE };

/** Other names for the same drawing. */
export const ALSO: Record<string, string> = {
  'sticky-note': 'note', 'post-it': 'note', 'post-it-note': 'note', memo: 'note', 'coffee-cup': 'coffee', 'takeaway-coffee': 'coffee', 'coffee-mug': 'mug', cup: 'mug', tea: 'tea-cup', teacup: 'tea-cup',
  smartphone: 'phone', mobile: 'phone', 'mobile-phone': 'phone', iphone: 'phone', computer: 'laptop', pc: 'monitor', screen: 'monitor', television: 'tv', ipad: 'tablet', headset: 'headphones', earphones: 'headphones', mic: 'microphone', controller: 'game-controller', gamepad: 'game-controller', camcorder: 'video-camera', charger: 'plug',
  alarm: 'alarm-clock', 'wall-clock': 'clock', wristwatch: 'watch', timer: 'hourglass', 'table-lamp': 'lamp', 'bedside-lamp': 'lamp', light: 'lamp', lightbulb: 'bulb', 'light-bulb': 'bulb', flashlight: 'torch', switch: 'light-switch',
  document: 'paper', page: 'paper', sheet: 'paper', bill: 'receipt', invoice: 'receipt', letter: 'envelope', mail: 'envelope', post: 'envelope', diary: 'notebook', journal: 'notebook', planner: 'notebook', magazine: 'newspaper', 'boarding-pass': 'ticket', passport: 'book', novel: 'book', textbook: 'book', recipe: 'clipboard', checklist: 'clipboard', list: 'clipboard', 'to-do-list': 'clipboard', diploma: 'certificate', 'sale-sign': 'sign', board: 'whiteboard', blackboard: 'whiteboard', chalkboard: 'whiteboard',
  brush: 'paintbrush', card: 'credit-card', 'bank-card': 'credit-card', money: 'cash', notes: 'cash', banknotes: 'cash', wad: 'cash', change: 'coins', penny: 'coin', pound: 'coin', purse: 'wallet', 'savings-jar': 'piggy-bank', moneybox: 'piggy-bank', present: 'gift', parcel: 'box', package: 'box', 'cardboard-box': 'box', 'delivery-box': 'box', bag: 'shopping-bag', 'carrier-bag': 'shopping-bag', 'grocery-bag': 'groceries', shopping: 'groceries', luggage: 'suitcase', rucksack: 'backpack', keys: 'key', lock: 'padlock',
  wine: 'wine-glass', 'water-glass': 'glass', water: 'glass', 'glass-of-water': 'glass', 'water-bottle': 'bottle', soda: 'can', 'soda-can': 'can', 'tin-can': 'tin', 'tuna-tin': 'tin', 'can-of-tuna': 'tin', 'cat-food': 'tin', beer: 'bottle', dish: 'plate', soup: 'bowl', cereal: 'bowl', ramen: 'noodles', pasta: 'noodles', 'frying-pan': 'pan', skillet: 'pan', 'fried-egg': 'fried-egg-pan', saucepan: 'pot', casserole: 'pot', teapot: 'kettle', chip: 'fries', chips: 'fries', loaf: 'bread', hamburger: 'burger', 'birthday-cake': 'cake', muffin: 'cupcake', biscuit: 'cookie', doughnut: 'donut', spud: 'potato', potatoes: 'potato', tomatoes: 'tomato', medicine: 'pill-bottle', pills: 'pill-bottle',
  spectacles: 'glasses', trainer: 'shoe', trainers: 'shoe', sneaker: 'shoe', shoes: 'shoe', shirt: 't-shirt', tee: 't-shirt', cap: 'hat', mop: 'broom', towel: 't-shirt', tissue: 'tissues', cushion: 'pillow', 'teddy-bear': 'teddy', toy: 'teddy', bandage: 'plaster', 'soccer-ball': 'football', roses: 'bouquet', flowers: 'bouquet', rose: 'flower', award: 'trophy', loudspeaker: 'megaphone', 'dumb-bell': 'dumbbell', weights: 'dumbbell', wrench: 'spanner', paint: 'paint-bucket', magnifier: 'magnifying-glass', die: 'dice', check: 'tick', checkmark: 'tick', x: 'cross',
  'coffee-table': 'round-table', 'dining-table': 'table', 'kitchen-table': 'table', worktop: 'counter', couch: 'sofa', settee: 'sofa', crib: 'cot', bookcase: 'bookshelf', shelves: 'bookshelf', closet: 'wardrobe', dresser: 'drawers', 'chest-of-drawers': 'drawers', 'filing-cabinet': 'drawers', 'side-table': 'nightstand', 'bedside-table': 'nightstand', carpet: 'rug', painting: 'picture', artwork: 'picture', refrigerator: 'fridge', freezer: 'fridge', oven: 'cooker', stove: 'cooker', bathtub: 'bath', washer: 'washing-machine', dryer: 'washing-machine', 'trash-can': 'bin', trash: 'bin', rubbish: 'bin', 'rubbish-bin': 'bin', dustbin: 'bin', 'garbage-can': 'bin', wastebasket: 'waste-basket', 'waste-paper-basket': 'waste-basket', doorway: 'door', 'front-door': 'door', 'house-plant': 'plant', houseplant: 'plant', 'pot-plant': 'plant', 'palm-tree': 'palm', 'pine-tree': 'pine', hedge: 'bush', streetlight: 'street-light', 'lamp-post': 'street-light', mailbox: 'post-box', letterbox: 'post-box', 'camp-fire': 'campfire', fire: 'campfire', van: 'car', truck: 'car', 'food-truck': 'market-stall', bike: 'bicycle', aeroplane: 'plane', airplane: 'plane', spaceship: 'rocket', ship: 'boat', skyscraper: 'building', tower: 'building', office: 'building', home: 'house', store: 'shop', cart: 'trolley', 'shopping-cart': 'trolley', 'cash-register': 'till', register: 'till', stall: 'market-stall', lectern: 'podium', rock: 'rocks', stones: 'rocks',
};

/** The library's own name for a thing, forgiving spaces, plurals, case and everyday synonyms. */
export function nameOf(name: string | undefined): string | undefined {
  if (!name) return undefined;
  const key = name.trim().toLowerCase().replace(/[\s_]+/g, '-');
  for (const k of [key, key.replace(/s$/, ''), key.replace(/es$/, '')]) {
    if (LIBRARY[k]) return k;
    if (ALSO[k]) return ALSO[k];
  }
  // "old desk lamp", "yellow sticky note": the words at the end say what it is.
  const cut = key.indexOf('-');
  return cut > 0 ? nameOf(key.slice(cut + 1)) : undefined;
}

export function thingFor(name: string | undefined): Thing | undefined {
  const key = nameOf(name);
  return key ? LIBRARY[key] : undefined;
}
