// SPDX-License-Identifier: 0BSD
export const dictionaries = {
  en: {
    live: 'Live', offline: 'Offline', temperature: 'Temperature', feelsLike: 'feels like',
    min: 'min', max: 'max', wind: 'Wind', gust: 'gusts', calm: 'calm', rain: 'Rain today',
    rate: 'rate', month: 'month', pressure: 'Pressure', up: 'rising', down: 'falling',
    steady: 'steady', humidity: 'Humidity', dewPoint: 'dew point', sun: 'Sun', uv: 'UV',
    sunrise: 'sunrise', sunset: 'sunset', last24: 'Last 24 hours', noData: 'No data yet',
    tempShort: 'Temperature', windShort: 'Wind', rainShort: 'Rain', pressureShort: 'Pressure',
    compass: 'N,NE,E,SE,S,SW,W,NW',
  },
  fr: {
    live: 'En direct', offline: 'Hors ligne', temperature: 'Température', feelsLike: 'ressentie',
    min: 'min', max: 'max', wind: 'Vent', gust: 'rafales', calm: 'calme', rain: "Pluie aujourd'hui",
    rate: 'intensité', month: 'mois', pressure: 'Pression', up: 'en hausse', down: 'en baisse',
    steady: 'stable', humidity: 'Humidité', dewPoint: 'point de rosée', sun: 'Soleil', uv: 'UV',
    sunrise: 'lever', sunset: 'coucher', last24: 'Dernières 24 heures',
    noData: 'Pas encore de données', tempShort: 'Température', windShort: 'Vent',
    rainShort: 'Pluie', pressureShort: 'Pression', compass: 'N,NE,E,SE,S,SO,O,NO',
  },
};

export function translator(language) {
  const words = dictionaries[language] ?? dictionaries.en;
  return (key) => words[key] ?? key;
}
