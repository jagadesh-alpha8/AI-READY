/** Plain names for the 36 key indicators (dimensions), as the reports print them: the glossary (utils/glossary.ts). */
import { DIMENSIONS } from './glossary.ts';

export const AREA_TITLES: Record<string, string> = DIMENSIONS;

export const areaTitle = (code: string, fallback = '') => AREA_TITLES[code] || fallback;
