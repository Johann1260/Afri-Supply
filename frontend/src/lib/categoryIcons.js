// Icônes des catégories (champ « icon » en base) : une seule table pour tout le site.
import { Buildings, Wrench, HardHat, Gear, Grains, Package, Lightning, TShirt, Truck, Drop, Hammer, ShieldCheck, Plug } from '@phosphor-icons/react';

export const CATEGORY_ICONS = { Wrench, HardHat, Gear, Buildings, Grains, Package, Lightning, TShirt, Truck, Drop, Hammer, ShieldCheck, Plug };

export const categoryIcon = (name) => CATEGORY_ICONS[name] || Buildings;
