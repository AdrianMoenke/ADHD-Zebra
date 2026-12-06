import { useMemo } from 'react';
import { LayoutDashboard, BarChart3, FileText, Download, ChevronRight, RotateCcw, History } from 'lucide-react';
import { AnalysisFile } from '../../../types';

export type TabId = 'overview' | 'statistics' | 'details' | 'export';

interface ResultSidebarProps {
    activeTab: TabId;
    onTabChange: (tab: TabId) => void;
    files: AnalysisFile[];
    activeFileIndex: number;
    onFileSelect: (index: number) => void;
    onReset: () => void;
    onShowHistory?: () => void;
}

export default function ResultSidebar({
    activeTab,
    onTabChange,
    files,
    activeFileIndex,
    onFileSelect,
    onReset,
    onShowHistory,
}: ResultSidebarProps) {
    // Sort files: Year ASC, then Halbjahr before Endjahr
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

    const finishedFiles = useMemo(
        () => sortedFiles.filter((f) => f.status === 'done'),
        [sortedFiles]
    );

    const detailsExpanded = activeTab === 'details';

    const handleDetailsClick = () => {
        onTabChange('details');
        // If no file selected yet, auto-select first finished file
        if (finishedFiles.length > 0 && activeTab !== 'details') {
            const firstFinishedIndex = sortedFiles.findIndex((f) => f.status === 'done');
            if (firstFinishedIndex >= 0) onFileSelect(firstFinishedIndex);
        }
    };

    const tabs = [
        { id: 'overview' as TabId, label: 'Übersicht', icon: LayoutDashboard },
        { id: 'statistics' as TabId, label: 'Statistiken', icon: BarChart3 },
        { id: 'details' as TabId, label: 'Details', icon: FileText, expandable: true },
        { id: 'export' as TabId, label: 'Export', icon: Download },
    ];

    return (
        <aside className="result-sidebar">
            {/* Header */}
            <div className="sidebar-header">
                <h2>Ergebnisse</h2>
            </div>

            {/* Navigation */}
            <nav className="sidebar-nav">
                {tabs.map((tab) => {
                    const Icon = tab.icon;
                    const isActive = activeTab === tab.id;

                    if (tab.expandable) {
                        return (
                            <div key={tab.id}>
                                <button
                                    className={`sidebar-item ${isActive ? 'active' : ''}`}
                                    onClick={handleDetailsClick}
                                >
                                    <Icon className="item-icon" />
                                    <span>{tab.label}</span>
                                    <ChevronRight
                                        className={`chevron ${detailsExpanded ? 'expanded' : ''}`}
                                    />
                                </button>

                                {/* Sub-menu for each Zeugnis */}
                                <div className={`sidebar-submenu ${detailsExpanded ? 'open' : ''}`}>
                                    {sortedFiles.map((file, index) => {
                                        if (file.status !== 'done') return null;
                                        const isSubActive = detailsExpanded && activeFileIndex === index;
                                        return (
                                            <button
                                                key={file.file_id}
                                                className={`sidebar-subitem ${isSubActive ? 'active' : ''}`}
                                                onClick={() => {
                                                    onTabChange('details');
                                                    onFileSelect(index);
                                                }}
                                            >
                                                <span className="sub-dot" />
                                                <span>
                                                    {file.year ? `Klasse ${file.year}` : file.filename}
                                                    {file.isHalfYear ? ' (HJ)' : ''}
                                                    {file.isRepeating && (
                                                        <span className="text-xs font-bold text-slate-700 bg-slate-200 rounded px-1 ml-1">Wdh.</span>
                                                    )}
                                                </span>
                                            </button>
                                        );
                                    })}
                                </div>
                            </div>
                        );
                    }

                    return (
                        <button
                            key={tab.id}
                            className={`sidebar-item ${isActive ? 'active' : ''}`}
                            onClick={() => onTabChange(tab.id)}
                        >
                            <Icon className="item-icon" />
                            <span>{tab.label}</span>
                        </button>
                    );
                })}
            </nav>

            {/* Footer actions */}
            <div className="sidebar-footer">
                <button className="sidebar-action" onClick={onReset}>
                    <RotateCcw size={16} />
                    <span>Neue Analyse starten</span>
                </button>
                {onShowHistory && (
                    <button className="sidebar-action" onClick={onShowHistory}>
                        <History size={16} />
                        <span>Frühere Analysen</span>
                    </button>
                )}
            </div>
        </aside>
    );
}
