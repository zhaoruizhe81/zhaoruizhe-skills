VALUE LABELS group 1 '第一组' 2 '第二组' 3 '第三组' /binary 1 '甲' 2 '乙'.
GRAPH /BAR(GROUPED)=COUNT BY group BY binary.
GRAPH /BAR(STACKED)=COUNT BY group BY binary.
GRAPH /PIE=COUNT BY group.
GRAPH /HISTOGRAM=score.
GRAPH /LINE(MULTIPLE)=MEAN(score) BY group BY binary.
