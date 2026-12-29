const TITLES = /^(dr|prof|professor|mr|mrs|ms|miss|mx|er|sir|smt|shri|sri)\.?$/i;

/** First name without a leading title: "Dr. Sarah Jenkins" -> "Sarah". */
export const getFirstName = (fullName) => {
  const words = (fullName || '').trim().split(/\s+/);
  while (words.length > 1 && TITLES.test(words[0])) words.shift();
  return words[0];
};
