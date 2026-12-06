import { AnalysisCategory } from "../types";

export const getCategoryLabel = (category: string) => {
    if (category === AnalysisCategory.COMPETENCE || category === "Competence") {
        return "Kompetenz";
    }
    if (category === AnalysisCategory.SYMPTOM || category === "Symptom") {
        return "Symptom";
    }
    if (category === AnalysisCategory.IRRELEVANT || category === "Irrelevant") {
        return "Kein Symptom/Kompetenz";
    }
    return category;
};
