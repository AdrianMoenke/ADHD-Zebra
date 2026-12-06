import { useState, useMemo } from 'react';
import { AnalysisFile, AnalysisMetrics, Annotation, AnnotationCreate, AnnotationUpdate } from '../../types';
import { useTutorial } from '../../contexts/TutorialContext';
import ResultSidebar, { TabId } from './result_components/ResultSidebar';
import OverviewTab from './result_components/overview/OverviewTab';
import StatisticsTab from './result_components/statistics/StatisticsTab';
import DetailsTab from './result_components/details/DetailsTab';
import ExportTab from './result_components/export/ExportTab';
import './Result.css';

interface ResultProps {
    files: AnalysisFile[];
    metrics: AnalysisMetrics | null;
    onReset: () => void;
    onUpdateAnnotation?: (fileId: string, annotationId: string, update: AnnotationUpdate) => Promise<void>;
    onCreateAnnotation?: (fileId: string, annotation: AnnotationCreate) => Promise<Annotation>;
    onDeleteAnnotation?: (fileId: string, annotationId: string) => Promise<void>;
    onShowHistory?: () => void;
}

export default function Result({ files, metrics, onReset, onUpdateAnnotation, onCreateAnnotation, onDeleteAnnotation, onShowHistory }: ResultProps) {
    const { setResultTab } = useTutorial();
    const [activeTab, setActiveTab] = useState<TabId>('overview');
    const [activeFileIndex, setActiveFileIndex] = useState(0);

    // Sort files consistently (Year ASC, Halbjahr first)
    const sortedFiles = useMemo(() => {
        if (!files) return [];
        return [...files].sort((a, b) => {
            const yearA = a.year || 0;
            const yearB = b.year || 0;
            if (yearA !== yearB) return yearA - yearB;
            if (a.isHalfYear === b.isHalfYear) return 0;
            return a.isHalfYear ? -1 : 1;
        });
    }, [files]);

    if (!files || files.length === 0) return null;

    const activeFile = sortedFiles[activeFileIndex];

    // Render the active tab content
    const renderContent = () => {
        switch (activeTab) {
            case 'overview':
                return <OverviewTab files={files} metrics={metrics} onNavigateToStatistics={() => setActiveTab('statistics')} />;
            case 'statistics':
                return <StatisticsTab files={files} metrics={metrics} />;
            case 'details':
                return <DetailsTab file={activeFile} onUpdateAnnotation={onUpdateAnnotation} onCreateAnnotation={onCreateAnnotation} onDeleteAnnotation={onDeleteAnnotation} />;
            case 'export':
                return <ExportTab files={files} metrics={metrics} />;
            default:
                return <OverviewTab files={files} metrics={metrics} onNavigateToStatistics={() => setActiveTab('statistics')} />;
        }
    };

    return (
        <div className="result-dashboard">
            <ResultSidebar
                activeTab={activeTab}
                onTabChange={(tab) => {
                    setActiveTab(tab);
                    setResultTab(tab);
                }}
                files={sortedFiles}
                activeFileIndex={activeFileIndex}
                onFileSelect={setActiveFileIndex}
                onReset={onReset}
                onShowHistory={onShowHistory}
            />
            <div className="result-content">
                {renderContent()}
            </div>
        </div>
    );
}
