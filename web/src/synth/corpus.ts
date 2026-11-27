import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const DEFAULT_WEB_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');

export interface LineItemSpec {
  sku: string;
  km: string;
  en: string;
  unitPriceUsd: number;
}

export interface MenuItemSpec {
  km: string;
  en: string;
  usd: number;
  khr: number;
}

export interface CourseSpec {
  code: string;
  km: string;
  en: string;
  credits: number;
}

export interface EntitiesCorpus {
  khmerNames: string[];
  englishNames: string[];
  khmerCompanies: string[];
  englishCompanies: string[];
  khmerAddresses: string[];
  englishAddresses: string[];
  lineItems: LineItemSpec[];
  menuItems: MenuItemSpec[];
  courses: CourseSpec[];
}

export interface KhmerTextCorpus {
  titles: string[];
  sectionHeaders: string[];
  paragraphs: string[];
  listItems: string[];
  captions: string[];
  footnotes: string[];
}

export interface EnglishTextCorpus {
  titles: string[];
  sectionHeaders: string[];
  paragraphs: string[];
  listItems: string[];
  captions: string[];
  footnotes: string[];
  codeSnippets: string[];
  formulas: string[];
}

export interface CorpusBundle {
  entities: EntitiesCorpus;
  khmer: KhmerTextCorpus;
  english: EnglishTextCorpus;
}

let cachedCorpus: CorpusBundle | null = null;

/**
 * Loads the fictional entities and Khmer/English text corpora from data/corpus/*.json.
 */
export function loadCorpusFromDisk(rootDir = DEFAULT_WEB_ROOT): CorpusBundle {
  if (cachedCorpus) return cachedCorpus;
  let corpusDir = path.resolve(rootDir, 'data/corpus');
  if (!fs.existsSync(corpusDir)) {
    corpusDir = path.resolve(DEFAULT_WEB_ROOT, 'data/corpus');
  }
  const entities = JSON.parse(
    fs.readFileSync(path.join(corpusDir, 'entities.json'), 'utf-8')
  ) as EntitiesCorpus;
  const khmer = JSON.parse(
    fs.readFileSync(path.join(corpusDir, 'khmer_corpus.json'), 'utf-8')
  ) as KhmerTextCorpus;
  const english = JSON.parse(
    fs.readFileSync(path.join(corpusDir, 'english_corpus.json'), 'utf-8')
  ) as EnglishTextCorpus;
  cachedCorpus = { entities, khmer, english };
  return cachedCorpus;
}
