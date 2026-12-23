// SPDX-License-Identifier: 0BSD
export const dictionaries = {
  en: {
    live: 'Live', offline: 'Offline', temperature: 'Temperature', feelsLike: 'feels like',
    min: 'min', max: 'max', wind: 'Wind', gust: 'gusts', calm: 'calm', rain: 'Rain today',
    rate: 'rate', month: 'month', pressure: 'Pressure', up: 'rising', down: 'falling',
    steady: 'steady', humidity: 'Humidity', dewPoint: 'dew point', sun: 'Sun', uv: 'UV',
    sunrise: 'sunrise', sunset: 'sunset', last24: 'Last 24 hours', noData: 'No data yet',
    tempShort: 'Temperature', windShort: 'Wind', rainShort: 'Rain', pressureShort: 'Pressure',
    compass: 'N,NE,E,SE,S,SW,W,NW', recordsTab: 'Records', archives: 'Archive',
    today: 'Today', thisMonth: 'This month', thisYear: 'This year', allTime: 'All time',
    tempMax: 'Highest temperature', tempMin: 'Lowest temperature', gustMax: 'Strongest gust',
    rateMax: 'Highest rain rate', wettestDay: 'Wettest day', pressureMax: 'Highest pressure',
    pressureMin: 'Lowest pressure', uvMax: 'Highest UV', solarMax: 'Highest radiation',
    report: 'Report', rainDays: 'Rain days', date: 'Date', direction: 'Direction',
    records: 'records', tooMany: 'Too many records: choose a shorter period (one year at most)', home: 'Now', graphs: 'Graphs', day: '24 h', week: '7 d',
    monthTab: 'Month', year: 'Year', custom: 'Dates', previous: 'Previous period',
    next: 'Next period', compare: 'Compare with the year before', average: 'average',
    total: 'total', maxGust: 'max gust', windRose: 'Wind rose', solar: 'Solar radiation',
    from: 'From', to: 'to', calmShare: 'calm',
    dailyMax: 'daily max', dailyMin: 'daily min', loading: 'Loading', failed: 'Data unavailable',
    theme: 'Display', themeAuto: 'Auto', themeDay: 'Day', themeNight: 'Night',
  },
  fr: {
    live: 'En direct', offline: 'Hors ligne', temperature: 'Température', feelsLike: 'ressentie',
    min: 'min', max: 'max', wind: 'Vent', gust: 'rafales', calm: 'calme', rain: "Pluie aujourd'hui",
    rate: 'intensité', month: 'mois', pressure: 'Pression', up: 'en hausse', down: 'en baisse',
    steady: 'stable', humidity: 'Humidité', dewPoint: 'point de rosée', sun: 'Soleil', uv: 'UV',
    sunrise: 'lever', sunset: 'coucher', last24: 'Dernières 24 heures',
    noData: 'Pas encore de données', tempShort: 'Température', windShort: 'Vent',
    rainShort: 'Pluie', pressureShort: 'Pression', compass: 'N,NE,E,SE,S,SO,O,NO', recordsTab: 'Records', archives: 'Archives',
    today: "Aujourd'hui", thisMonth: 'Ce mois', thisYear: 'Cette année', allTime: 'Depuis le début',
    tempMax: 'Température max', tempMin: 'Température min', gustMax: 'Rafale max',
    rateMax: 'Intensité de pluie max', wettestDay: 'Jour le plus pluvieux',
    pressureMax: 'Pression max', pressureMin: 'Pression min', uvMax: 'UV max',
    solarMax: 'Rayonnement max', report: 'Bilan', rainDays: 'Jours de pluie', date: 'Date',
    direction: 'Direction', records: 'relevés',
    tooMany: 'Trop de relevés : choisissez une période plus courte (un an au plus)', home: 'Accueil', graphs: 'Graphiques', day: '24 h',
    week: '7 j', monthTab: 'Mois', year: 'Année', custom: 'Dates', previous: 'Période précédente',
    next: 'Période suivante', compare: "Comparer à l'année précédente", average: 'moyenne',
    total: 'total', maxGust: 'rafale max', windRose: 'Rose des vents', solar: 'Rayonnement solaire',
    from: 'Du', to: 'au', calmShare: 'calme',
    dailyMax: 'max du jour', dailyMin: 'min du jour', loading: 'Chargement',
    failed: 'Données indisponibles', theme: 'Affichage', themeAuto: 'Auto', themeDay: 'Jour', themeNight: 'Nuit',
  },
};

export function translator(language) {
  const words = dictionaries[language] ?? dictionaries.en;
  return (key) => words[key] ?? key;
}
